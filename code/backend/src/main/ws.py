"""WebSocket 端点：握手 → 入座/观战 → 信封分发到 RoomActor（04 §9）。

路径（两套等价，Nginx 把 `/pokerws/` 转到 `/ws`）：
  - `GET /ws/rooms/{room_code}?token=<JWT>`（S6 任务书口径）
  - `GET /ws?token=<JWT>&code=<room_code>`（04 §9.1 的冻结口径）

握手纪律（04 §9.1）：
  - 邀请码即入场凭证：**不要求群成员**，但要求 JWT 有效、群未停用、房未关闭；
  - `guest_allow=false` 的房拒绝非成员（4003 `ROOM_GUEST_FORBIDDEN`）；
  - 满座仍有观战位：连接保持，`self_seat=null`，先下发 `room.welcome` 再下发 `state.snapshot`；
  - 4 座 + 40 个观战位都满：`error{ROOM_SPECTATE_FULL}` + 关闭码 4005。

本文件只做「鉴权 + 连接 + 信封」，座位/观战/收桌判定全在 `realtime/room.py`。
"""

from __future__ import annotations

import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from common.bizCommon import BizError
from common.loggingCommon import get_logger
from config.basicSettings import DEFAULT_CHAT_LIMIT
from config.localSettings import settings
from main.deps import current_user_from_token
from processor import roomService
from realtime import persist
from realtime.manager import room_manager
from realtime.snapshot import welcomePayload
from schemas.ws import (
    CLOSE_BAD_VERSION,
    CLOSE_FORBIDDEN,
    CLOSE_ROOM_NOT_FOUND,
    CLOSE_SPECTATE_FULL,
    CLOSE_UNAUTHORIZED,
    PROTOCOL_VERSION,
    parse_envelope,
    ws_error,
)

router = APIRouter(tags=["ws"])
logger = get_logger("poker.ws")


async def _reject(websocket: WebSocket, code: str, message: str, closeCode: int) -> None:
    """握手/协议失败：先发 `error`，再按 04 §9.1 的关闭码断开。"""
    try:
        await websocket.send_json(ws_error(code, message))
    finally:
        await websocket.close(code=closeCode)


@router.websocket("/ws/rooms/{room_code}")
async def websocket_room(
    websocket: WebSocket, room_code: str, token: str = "", code: str = ""
) -> None:
    await _serve(websocket, room_code or code, token)


@router.websocket("/ws")
async def websocket_root(websocket: WebSocket, token: str = "", code: str = "") -> None:
    await _serve(websocket, code, token)


async def _serve(websocket: WebSocket, roomCode: str, token: str) -> None:
    await websocket.accept()

    user = await run_in_threadpool(current_user_from_token, token) if token else None
    if user is None:
        await _reject(websocket, "UNAUTHORIZED", "", CLOSE_UNAUTHORIZED)
        return
    if user.active_flag == "0":
        await _reject(websocket, "FORBIDDEN", "该账号已被停用", CLOSE_FORBIDDEN)
        return

    try:
        meta = await run_in_threadpool(roomService.roomMetaByCode, user.login_id, roomCode)
    except BizError as error:
        closeCode = CLOSE_FORBIDDEN if error.code == "GROUP_DISABLED" else CLOSE_ROOM_NOT_FOUND
        await _reject(websocket, error.code, error.message, closeCode)
        return

    isMember = bool(meta.get("is_member"))
    if not isMember and not meta.get("guest_allow", True):
        await _reject(websocket, "ROOM_GUEST_FORBIDDEN", "", CLOSE_FORBIDDEN)
        return

    if room_manager.get(meta["room_code"]) is None and room_manager.active_count() >= settings.max_active_rooms:
        await _reject(websocket, "ROOM_LIMIT_REACHED", "", CLOSE_ROOM_NOT_FOUND)
        return

    actor = room_manager.get_or_create(meta)
    loginID = user.login_id
    capacityError = ""
    joinedSeat = False

    # 入座/观战判定与 attach 在同一把锁内完成，避免两个人抢最后一个座位
    async with actor.lock:
        actor.remember(loginID, user.display_name, meta.get("member_role", ""), isMember)
        existing = actor.slot_of_login(loginID)
        wasOffline = existing is not None and not existing.connected
        seated = existing is not None
        if not seated and actor.player_count() < 4:
            seated = actor.takeSeat(loginID) == "ok"
            joinedSeat = seated
        if not seated and actor.slot_of_login(loginID) is None:
            # 四座已满：没有观战位（未开放观战 / 40 个名额用完）就断开
            if (not actor.spectate_allow) or actor.observerCount() >= settings.spectate_total:
                capacityError = "ROOM_SPECTATE_FULL"
        if not capacityError:
            actor.attach(loginID, websocket)

    if capacityError:
        await _reject(websocket, capacityError, "", CLOSE_SPECTATE_FULL)
        return

    chat = await run_in_threadpool(persist.load_messages, actor.room_id, DEFAULT_CHAT_LIMIT)

    async with actor.lock:
        # 顺序固定：room.welcome → state.snapshot（04 §9.1）
        await actor.send(
            loginID,
            actor.envelope("room.welcome", welcomePayload(actor, loginID, chat)),
        )
        await actor.pushSnapshotTo(loginID)
        if joinedSeat:
            slot = actor.slot_of_login(loginID)
            await actor.emit(
                "event.seat_changed",
                {
                    "seat": slot.seat if slot else None,
                    "login_id": loginID,
                    "display_name": user.display_name,
                    "is_guest": actor.isGuest(loginID),
                    "connected": True,
                    "reason": "join",
                },
            )
            await actor.pushAll()
        elif wasOffline:
            # 掉线座位保留期内重连（04 §9.7）：恢复在线态，不重放历史动效
            slot = actor.slot_of_login(loginID)
            await actor.emit(
                "event.seat_changed",
                {
                    "seat": slot.seat if slot else None,
                    "login_id": loginID,
                    "display_name": slot.display_name if slot else user.display_name,
                    "is_guest": actor.isGuest(loginID),
                    "connected": True,
                    "reason": "online",
                },
            )
            await actor.pushAll()

    logger.info(
        "连接建立 room=%s login=%s seat=%s guest=%s",
        actor.code,
        loginID,
        actor.seat_of_login(loginID),
        actor.isGuest(loginID),
    )

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                payload = json.loads(raw)
            except (TypeError, ValueError):
                await actor.sendError(loginID, "BAD_MESSAGE")
                continue
            envelope = parse_envelope(payload)
            if envelope is None:
                await actor.sendError(loginID, "BAD_MESSAGE")
                continue
            if envelope["v"] != PROTOCOL_VERSION:
                await _reject(websocket, "BAD_VERSION", "", CLOSE_BAD_VERSION)
                break
            try:
                await actor.handle(loginID, envelope)
            except Exception as error:  # noqa: BLE001 单条消息异常不能影响其他人
                logger.warning(
                    "处理消息失败 room=%s login=%s type=%s: %s",
                    actor.code,
                    loginID,
                    envelope["type"],
                    error,
                )
                await actor.sendError(loginID, "INTERNAL")
            if actor.closed:
                try:
                    await websocket.close()
                except RuntimeError:
                    pass
                break
    except (WebSocketDisconnect, RuntimeError):
        logger.info("连接断开 room=%s login=%s", actor.code, loginID)
    finally:
        async with actor.lock:
            actor.detach(loginID, websocket)
            if not actor.closed:
                slot = actor.slot_of_login(loginID)
                if slot is not None and not slot.connected:
                    # 掉线只标记 + 保留座位 `SEAT_RESERVE_SECONDS`，不托管、不判逃跑（07 §0.5）
                    await actor.emit(
                        "event.seat_changed",
                        {
                            "seat": slot.seat,
                            "login_id": loginID,
                            "display_name": slot.display_name,
                            "is_guest": bool(slot.is_guest),
                            "connected": False,
                            "reason": "offline",
                        },
                    )
                await actor.pushAll()
        logger.info(
            "连接关闭 room=%s login=%s seat=%s",
            actor.code,
            loginID,
            actor.seat_of_login(loginID),
        )


__all__ = ["router"]
