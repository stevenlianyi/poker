"""房间、邀请码与聊天路由（04 §6，7 个端点）。

分层纪律（01 §2）：本文件只做「解析参数 → 群上下文 → 调 roomService → 套响应模型」。
权限、模板可见性、邀请码、事务、审计与快照冻结都在 `processor/roomService.py`；
座位/观战/收桌广播在 `realtime/room.py`，本文件只做「DB 已落库后的内存收尾」。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from config.basicSettings import DEFAULT_CHAT_LIMIT, DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from config.localSettings import settings
from main.deps import (
    CurrentUser,
    GroupContext,
    current_group,
    current_user,
    current_user_optional,
)
from processor import groupService, roomService
from realtime.manager import room_manager
from schemas.auth import OkResponse
from schemas.room import (
    CloseRoomRequest,
    CreateRoomRequest,
    RoomDetailResponse,
    RoomJoinResponse,
    RoomListResponse,
    RoomMessageCreateRequest,
    RoomMessageListResponse,
    RoomMessageResponse,
    RoomResponse,
)

router = APIRouter(prefix="/rooms", tags=["rooms"])


def _groupOf(user: CurrentUser, groupCode: str, fallback: GroupContext) -> GroupContext:
    """请求体里的 `group_code` 优先；缺省用当前群（04 §1 的解析顺序）。"""
    code = (groupCode or "").strip()
    if not code or code == fallback.group_code:
        return fallback
    return GroupContext(**groupService.resolveGroupContext(user.login_id, code))


def _clamp_limit(limit: int) -> int:
    """列表上限：默认 20、最大 100（04 §1）。"""
    try:
        value = int(limit)
    except (TypeError, ValueError):
        return DEFAULT_PAGE_LIMIT
    if value <= 0:
        return DEFAULT_PAGE_LIMIT
    return min(value, MAX_PAGE_LIMIT)


@router.get("", response_model=RoomListResponse, summary="群大厅房间列表")
def list_rooms(
    limit: int = DEFAULT_PAGE_LIMIT,
    before_id: int = 0,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """只列本群 OPEN/PLAYING 房；跨群请求由 `current_group` 直接 403（04 §6 #26）。"""
    return {
        "rooms": roomService.listRooms(
            user.login_id,
            context.group_id,
            context.group_code,
            context.group_name,
            limit=_clamp_limit(limit),
            beforeID=before_id,
            liveCountsOf=room_manager.live_counts,
        )
    }


@router.post("", response_model=RoomResponse, summary="开桌（冻结规则快照）")
def create_room(
    payload: CreateRoomRequest,
    user: CurrentUser = Depends(current_user),
    context: GroupContext = Depends(current_group),
) -> dict:
    """群成员开桌：模板可见 → 冻结快照 → 6 位邀请码 → 写 `pk_room`（04 §6 #27）。"""
    context = _groupOf(user, payload.group_code, context)
    if room_manager.active_count() >= settings.max_active_rooms:
        raise roomService.RoomServiceError("ROOM_LIMIT_REACHED")
    overrides = {}
    if payload.decks is not None:
        overrides["decks"] = payload.decks
    result = roomService.createRoom(
        user.login_id,
        context.group_id,
        context.group_code,
        payload.room_name,
        payload.template_id,
        guestAllow=True if payload.guest_allow is None else bool(payload.guest_allow),
        spectateAllow=True if payload.spectate_allow is None else bool(payload.spectate_allow),
        overrides=overrides,
    )
    # 创建即注册演员：大厅的实时座位数/观战数从这里开始有值（任务书 S6-1）
    room_manager.get_or_create(result["meta"])
    return {"room": result["room"]}


@router.get("/code/{room_code}", response_model=RoomJoinResponse, summary="凭邀请码取房")
def get_room_by_code(
    room_code: str,
    user: CurrentUser | None = Depends(current_user_optional),
) -> dict:
    """公开端点：邀请码即凭证，**不要求群成员**（04 §6 #28、01 §6.3 唯一例外）。"""
    loginID = user.login_id if user is not None else ""
    actor = room_manager.get(room_code)
    seated, spectators = actor.live_counts() if actor is not None else (0, 0)
    viewerCounts = actor.spectator_counts() if actor is not None else None
    return roomService.getByCode(
        loginID,
        room_code,
        seatedCount=seated,
        spectatorCount=spectators,
        viewerCounts=viewerCounts,
    )


@router.get("/{room_id}", response_model=RoomDetailResponse, summary="房间详情")
def get_room(
    room_id: int,
    user: CurrentUser = Depends(current_user),
) -> dict:
    """群成员或房内参与者可读；客队只看自己参与过的房（04 §6 #29）。"""
    actor = room_manager.get_by_room_id(room_id)
    seated, spectators = actor.live_counts() if actor is not None else (0, 0)
    return roomService.getRoom(
        user.login_id,
        room_id,
        isParticipant=bool(actor is not None and actor.isParticipant(user.login_id)),
        seatedCount=seated,
        spectatorCount=spectators,
    )


@router.post("/{room_id}/close", response_model=OkResponse, summary="收桌")
async def close_room(
    room_id: int,
    payload: CloseRoomRequest | None = None,
    user: CurrentUser = Depends(current_user),
) -> dict:
    """房主 / 群主 / 群管理员收桌，不要求入座；重复收桌幂等（04 §6 #30）。"""
    reason = payload.reason if payload is not None else ""
    result = await run_in_threadpool(roomService.closeRoom, user.login_id, room_id, reason)
    actor = room_manager.get(result["room_code"])
    if actor is not None and result.get("changed"):
        # DB 已 CLOSED：内存侧广播 event.room_closed 并回收演员（不重复落库）
        await actor.closeFromService(user.login_id)
    return {"ok": True}


@router.get("/{room_id}/messages", response_model=RoomMessageListResponse, summary="最近聊天")
def list_messages(
    room_id: int,
    limit: int = DEFAULT_CHAT_LIMIT,
    before_id: int = 0,
    user: CurrentUser = Depends(current_user),
) -> dict:
    """群成员或房内参与者可读；默认 50 条、按时间正序（04 §6 #31）。"""
    actor = room_manager.get_by_room_id(room_id)
    return {
        "messages": roomService.listMessages(
            user.login_id,
            room_id,
            isParticipant=bool(actor is not None and actor.isParticipant(user.login_id)),
            limit=limit,
            beforeID=before_id,
        )
    }


@router.post("/{room_id}/messages", response_model=RoomMessageResponse, summary="发送聊天")
async def post_message(
    room_id: int,
    payload: RoomMessageCreateRequest,
    user: CurrentUser = Depends(current_user),
) -> dict:
    """房内参与者发言：1–200 字，5 秒 3 条（04 §6 #32、§9.9）；落库后广播 `chat.message`。"""
    actor = room_manager.get_by_room_id(room_id)
    participant = bool(actor is not None and actor.isParticipant(user.login_id))
    if actor is not None and participant and not actor.allowChat(user.login_id):
        raise roomService.RoomServiceError("CHAT_TOO_FAST")
    message = await run_in_threadpool(
        roomService.postMessage, user.login_id, room_id, payload.content, participant
    )
    if actor is not None and not actor.closed:
        await actor.broadcast(actor.envelope("chat.message", message, memorable=True))
    return {"message": message}
