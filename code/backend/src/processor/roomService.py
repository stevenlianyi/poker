"""房间域服务：开桌、邀请码、入房校验、收桌、聊天（04 §6）。

职责边界（01 §2）：
  - 路由只解析参数、调本模块、套响应模型；
  - 本模块负责权限（群成员 / 房主 / 群主 / 群管理员）、模板可见性、快照冻结、
    邀请码生成、事务与审计；
  - 房态（座位、连接、观战绑定、seq）只在内存 `realtime/room.py`，本模块**不知道**座位细节：
    `seated_count` / `spectator_count` 由路由从 `RoomActor` 取实时值传入；
  - Actor 的创建/恢复由 `main` 层调 `realtime/manager.py` 完成（processor 不依赖 realtime），
    本模块只提供 `metaOf()` 这份「建演员所需的只读元信息」。

事务口径（01 §7.4）：开桌 = `pk_room` + `pk_audit_log` 同事务；收桌 = `pk_room` 状态
+ 未收口场次 ABORTED + 审计同事务。校验失败一律在写库之前抛出。
"""

from __future__ import annotations

import re
import secrets

from common import miscCommon as misc
from common import mysqlCommon
from common.bizCommon import BizError
from common.loggingCommon import get_logger
from config.basicSettings import (
    CHAT_MAX_LENGTH,
    DEFAULT_CHAT_LIMIT,
    DEFAULT_SPECTATE_LIMIT_PER_SEAT,
    DEFAULT_SPECTATE_TOTAL,
    INVITE_CODE_PATTERN,
)
from game.families import registry
from processor import accountService, groupService, ruleService

logger = get_logger("poker.room")

# ---- 房间状态（02 §3.7）----
ROOM_OPEN = "OPEN"
ROOM_PLAYING = "PLAYING"
ROOM_CLOSED = "CLOSED"
ROOM_STATUS_LIST = (ROOM_OPEN, ROOM_PLAYING, ROOM_CLOSED)

# ---- 场次状态（02 §3.8）----
GAME_PLAYING = "PLAYING"
GAME_FINISHED = "FINISHED"
GAME_ABORTED = "ABORTED"

# ---- 审计动作码（02 §3.12 白名单）----
ACTION_ROOM_CREATE = "ROOM_CREATE"
ACTION_ROOM_CLOSE = "ROOM_CLOSE"
TARGET_ROOM = "ROOM"

_CODE_PATTERN = re.compile(INVITE_CODE_PATTERN)
# 邀请码生成：首位 1–9（02 §3.7）；冲突重试次数按 S6 任务书 ≤5
ROOM_CODE_MIN = 100000
ROOM_CODE_RANGE = 900000
ROOM_CODE_RETRY = 5

ROOM_NAME_MAX = 64
_DEFAULT_LIST_LIMIT = 20
_MAX_LIST_LIMIT = 100


class RoomServiceError(BizError):
    """房间域业务异常（HTTP 状态 + 错误码 + 中文提示）。"""


# ---------------------------------------------------------------- 小工具


def _text(row: dict, key: str) -> str:
    value = (row or {}).get(key)
    return "" if value is None else str(value).strip()


def _int(row: dict, key: str) -> int:
    return mysqlCommon.toIntSafe((row or {}).get(key))


def _flag(value) -> bool:
    return str(value or "").strip() in ("1", "true", "True")


def _iso(ymdhms: str) -> str:
    value = (ymdhms or "").strip()
    return misc.ymdhmsToIso(value) if value else ""


def _randomRoomCode() -> str:
    """6 位邀请码：首位 1–9，其余 0–9（`^[1-9][0-9]{5}$`）。"""
    return str(ROOM_CODE_MIN + secrets.randbelow(ROOM_CODE_RANGE))


def isInviteCode(roomCode: str) -> bool:
    return bool(_CODE_PATTERN.match((roomCode or "").strip()))


def _requireCode(roomCode: str) -> str:
    code = (roomCode or "").strip()
    if not isInviteCode(code):
        raise RoomServiceError("INVITE_CODE_FORMAT")
    return code


def _userName(loginID: str) -> str:
    """昵称：查不到就掩码展示（01 §13.1：日志与协议都不发整号）。"""
    row = accountService.loadUserRow(loginID) if loginID else {}
    return _text(row, "nickName") or misc.maskLogin(loginID)


def _familyName(ruleFamilyCode: str) -> str:
    plugin = registry.get(ruleFamilyCode)
    if plugin is not None:
        return plugin.display_name
    return (ruleFamilyCode or "").strip()


def _live(liveCountsOf, roomCode: str) -> tuple[int, int]:
    if liveCountsOf is None:
        return 0, 0
    try:
        seated, spectators = liveCountsOf(roomCode)
    except Exception:  # noqa: BLE001 内存房态取不到不影响 REST 读
        return 0, 0
    return int(seated or 0), int(spectators or 0)


# ---------------------------------------------------------------- 出参形状


def roomOut(
    row: dict,
    groupCode: str = "",
    groupName: str = "",
    seatedCount: int = 0,
    spectatorCount: int = 0,
    hostName: str = "",
) -> dict:
    """04 §6 的 room 结构。"""
    ruleFamilyCode = _text(row, "ruleFamilyCode")
    snapshot = row.get("ruleSnapshot")
    if not isinstance(snapshot, dict):
        snapshot = {}
    templateID = _int(row, "templateID")
    closedAt = _text(row, "closedYMDHMS")
    return {
        "rec_id": _int(row, "recID"),
        "room_code": _text(row, "roomCode"),
        "room_name": _text(row, "roomName"),
        "group_code": groupCode,
        "group_name": groupName,
        "host_login_id": _text(row, "hostLoginID"),
        "host_name": hostName or _userName(_text(row, "hostLoginID")),
        "rule_family_code": ruleFamilyCode,
        "rule_family_name": _familyName(ruleFamilyCode),
        "template_id": templateID or None,
        "template_name": _text(snapshot, "templateName"),
        "rule_snapshot": snapshot,
        "guest_allow": _flag(_text(row, "guestAllowFlag") or "1"),
        "spectate_allow": _flag(_text(row, "spectateAllowFlag") or "1"),
        "room_status": _text(row, "roomStatus") or ROOM_OPEN,
        "seated_count": int(seatedCount or 0),
        "spectator_count": int(spectatorCount or 0),
        "created_at": _iso(_text(row, "createdYMDHMS")),
        "closed_at": _iso(closedAt) or None,
    }


def joinOut(
    row: dict,
    isMember: bool,
    seatedCount: int = 0,
    spectatorCount: int = 0,
    viewerCounts: list[int] | None = None,
) -> dict:
    """04 §6 的 join 段。

    `can_join`：还有空座位且（本群成员或该房允许客队）；
    `can_spectate`：满座 + 允许观战 + 全房 40 个观战位未满；
    `need_guest_allow`：非成员且 `guest_allow=false`，此时两者都为 false。
    """
    status = _text(row, "roomStatus") or ROOM_OPEN
    guestAllow = _flag(_text(row, "guestAllowFlag") or "1")
    spectateAllow = _flag(_text(row, "spectateAllowFlag") or "1")
    seated = int(seatedCount or 0)
    spectators = int(spectatorCount or 0)
    needGuestAllow = (not isMember) and (not guestAllow)
    canJoin = status != ROOM_CLOSED and seated < 4 and (isMember or guestAllow)
    canSpectate = (
        status != ROOM_CLOSED
        and spectateAllow
        and seated >= 4
        and spectators < DEFAULT_SPECTATE_TOTAL
        and (isMember or guestAllow)
    )
    if status == ROOM_CLOSED:
        message = "房间已经关闭"
    elif needGuestAllow:
        message = "该牌桌不接待客队"
    elif canJoin:
        message = "还有空位，可以直接入座"
    elif canSpectate:
        message = "牌桌已满，可旁观一位玩家"
    elif spectateAllow:
        message = "围观人数已满，暂时进不去"
    else:
        message = "牌桌已满，且未开放观战"
    counts = [int(item or 0) for item in (viewerCounts or [])][:4]
    counts += [0] * (4 - len(counts))
    return {
        "can_join": canJoin,
        "can_spectate": canSpectate,
        "is_member": isMember,
        "need_guest_allow": needGuestAllow,
        "message": message,
        "deny_code": "ROOM_GUEST_FORBIDDEN" if needGuestAllow else None,
        "seated_count": seated,
        "spectator_count": spectators,
        "spectate_limit_per_seat": DEFAULT_SPECTATE_LIMIT_PER_SEAT,
        "seat_viewer_counts": counts,
    }


def messageOut(row: dict) -> dict:
    """04 §9.4 的 chat.message 结构（REST 与 WS 共用）。"""
    loginID = _text(row, "loginID")
    return {
        "id": _int(row, "recID"),
        "room_id": _int(row, "roomID"),
        "login_id": loginID or None,
        "user_name": _text(row, "userName") or (_userName(loginID) if loginID else "系统"),
        "kind": _text(row, "messageKind") or "chat",
        "content": _text(row, "content"),
        "created_at": _iso(_text(row, "createdYMDHMS")),
    }


def metaOf(row: dict) -> dict:
    """建 `RoomActor` 所需的只读元信息（不含量化房态）。

    座位/观战/连接一律不在这里恢复：S6 的房态只在内存，进程重启后按 01 §9.2
    由 `persist.close_stale_rooms` 统一收桌，不存在「从库恢复座位」的路径。
    """
    groupID = _int(row, "groupID")
    groupRow = mysqlCommon.query_pk_group_by_id(groupID) if groupID > 0 else {}
    ruleFamilyCode = _text(row, "ruleFamilyCode")
    snapshot = row.get("ruleSnapshot")
    if not isinstance(snapshot, dict):
        snapshot = {}
    return {
        "room_id": _int(row, "recID"),
        "room_code": _text(row, "roomCode"),
        "room_name": _text(row, "roomName"),
        "host_login_id": _text(row, "hostLoginID"),
        "group_id": groupID,
        "group_code": _text(groupRow, "groupCode"),
        "group_name": _text(groupRow, "groupName"),
        "rule_family_code": ruleFamilyCode,
        "rule_family_name": _familyName(ruleFamilyCode),
        "template_id": _int(row, "templateID"),
        "template_name": _text(snapshot, "templateName"),
        "rule_snapshot": snapshot,
        "guest_allow": _flag(_text(row, "guestAllowFlag") or "1"),
        "spectate_allow": _flag(_text(row, "spectateAllowFlag") or "1"),
        "room_status": _text(row, "roomStatus") or ROOM_OPEN,
    }


# ---------------------------------------------------------------- 读写小件


def _audit(groupID: int, operatorLoginID: str, actionCode: str, targetID: str, detail: dict) -> None:
    """写审计（事务内）：失败抛 DB_WRITE_FAILED，由事务回滚。"""
    now = misc.getTime()
    rtn = mysqlCommon.insert_pk_audit_log(
        mysqlCommon.PK_AUDIT_LOG_TABLE,
        {
            "groupID": mysqlCommon.toIntSafe(groupID),
            "operatorLoginID": operatorLoginID,
            "actionCode": actionCode,
            "targetType": TARGET_ROOM,
            "targetID": (targetID or "")[:64],
            "detailJson": detail or {},
            "createdYMDHMS": now,
            "regID": operatorLoginID,
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if rtn <= 0:
        raise RoomServiceError("DB_WRITE_FAILED")


def _loadRoom(roomID: int) -> dict:
    row = mysqlCommon.query_pk_room_by_id(roomID)
    if not row:
        raise RoomServiceError("ROOM_NOT_FOUND")
    return row


def _loadRoomByCode(roomCode: str) -> dict:
    row = mysqlCommon.query_pk_room_by_code(_requireCode(roomCode))
    if not row:
        raise RoomServiceError("ROOM_NOT_FOUND")
    return row


def _groupRow(groupID: int) -> dict:
    row = mysqlCommon.query_pk_group_by_id(groupID) if mysqlCommon.toIntSafe(groupID) > 0 else {}
    if not row:
        raise RoomServiceError("ROOM_NOT_FOUND", "房间所属好友群不存在")
    return row


def _isMember(loginID: str, groupID: int) -> bool:
    if not loginID:
        return False
    return bool(mysqlCommon.query_pk_group_member(groupID, loginID))


def _roomContext(row: dict, loginID: str) -> tuple[dict, bool, str, str]:
    """房间所属群 + 呼叫者是否成员。群停用整房拒绝（04 §9.1）。"""
    groupID = _int(row, "groupID")
    groupRow = _groupRow(groupID)
    groupStatus = (_text(groupRow, "groupStatus") or groupService.GROUP_ENABLED).upper()
    if groupStatus != groupService.GROUP_ENABLED:
        raise RoomServiceError("GROUP_DISABLED")
    return groupRow, _isMember(loginID, groupID), _text(groupRow, "groupCode"), _text(groupRow, "groupName")


# ---------------------------------------------------------------- 开桌


def createRoom(
    loginID: str,
    groupID: int,
    groupCode: str,
    roomName: str,
    templateID: int,
    guestAllow: bool = True,
    spectateAllow: bool = True,
    overrides: dict | None = None,
) -> dict:
    """开桌（04 §6 #27）：群成员 + 模板可见 → 冻结快照 → 生成邀请码 → 写 `pk_room`。

    返回 `{"room": roomOut, "meta": metaOf}`；`meta` 供 `main` 层注册 `RoomActor`。
    客队禁止开桌（04 §9.10）：`groupService.assertMember` 已挡在第一步。
    `overrides` 只接受 room-scope 参数（当前为副数、出牌限时）。
    """
    name = (roomName or "").strip()
    if not name or len(name) > ROOM_NAME_MAX:
        raise RoomServiceError("ROOM_NAME_REQUIRED")

    groupService.assertMember(loginID, groupID)
    if mysqlCommon.query_pk_room_active_by_host(groupID, loginID):
        raise RoomServiceError("ROOM_PLAYING", "你已有一桌未收桌的牌局")

    templateRow = mysqlCommon.query_pk_rule_template_by_id(templateID)
    if not templateRow or not _flag(templateRow.get("activeFlag")):
        raise RoomServiceError("TEMPLATE_NOT_FOUND")
    templateGroupID = _int(templateRow, "groupID")
    if templateGroupID not in (0, mysqlCommon.toIntSafe(groupID)):
        raise RoomServiceError("NOT_GROUP_MEMBER", "不能使用其他群的规则模板")

    ruleFamilyCode = _text(templateRow, "ruleFamilyCode")
    # 快照只在这里生成一次；之后改模板不影响本房间（03 §6.2、04 §5.4）
    snapshot = ruleService.buildSnapshot(ruleFamilyCode, templateID, overrides)

    recID = 0
    roomCode = ""
    lastError: RoomServiceError | None = None
    for _ in range(ROOM_CODE_RETRY):
        code = _randomRoomCode()
        if mysqlCommon.query_pk_room_by_code(code, includeDeleted=True):
            continue  # 邀请码全局唯一且不回收（04 §6）
        now = misc.getTime()
        dataSet = {
            "roomCode": code,
            "groupID": mysqlCommon.toIntSafe(groupID),
            "roomName": name,
            "hostLoginID": loginID,
            "templateID": mysqlCommon.toIntSafe(templateID),
            "ruleFamilyCode": ruleFamilyCode,
            "ruleSnapshot": snapshot,
            "guestAllowFlag": "1" if guestAllow else "0",
            "spectateAllowFlag": "1" if spectateAllow else "0",
            "roomStatus": ROOM_OPEN,
            "createdYMDHMS": now,
            "regID": loginID,
            "regYMDHMS": now,
            "delFlag": "0",
        }
        try:
            with mysqlCommon.transaction():
                recID = mysqlCommon.insert_pk_room(mysqlCommon.PK_ROOM_TABLE, dataSet)
                if recID <= 0:
                    raise RoomServiceError("DB_WRITE_FAILED")
                _audit(
                    groupID,
                    loginID,
                    ACTION_ROOM_CREATE,
                    str(recID),
                    {
                        "roomCode": code,
                        "templateID": mysqlCommon.toIntSafe(templateID),
                        "ruleFamilyCode": ruleFamilyCode,
                        "guestAllow": bool(guestAllow),
                        "spectateAllow": bool(spectateAllow),
                    },
                )
            roomCode = code
            break
        except RoomServiceError as error:
            recID = 0
            lastError = error
            if mysqlCommon.query_pk_room_by_code(code, includeDeleted=True):
                continue  # 唯一键冲突：换一个码重试
            raise

    if recID <= 0:
        if lastError is None:
            raise RoomServiceError("ROOM_CODE_EXHAUSTED")
        raise lastError

    logger.info(
        "开桌 login=%s group=%s code=%s room=%s", loginID, groupCode, roomCode, recID
    )
    row = _loadRoom(recID)
    return {
        "room": roomOut(row, groupCode=groupCode, seatedCount=0, spectatorCount=0),
        "meta": metaOf(row),
    }


# ---------------------------------------------------------------- 读取


def listRooms(
    loginID: str,
    groupID: int,
    groupCode: str,
    groupName: str = "",
    limit: int = _DEFAULT_LIST_LIMIT,
    beforeID: int = 0,
    liveCountsOf=None,
) -> list[dict]:
    """群大厅：只列本群 OPEN/PLAYING 房（04 §6 #26）；跨群一律 403。"""
    groupService.assertMember(loginID, groupID)
    rows = mysqlCommon.query_pk_room_list(
        groupID,
        limitNum=mysqlCommon.clampLimit(limit, default=_DEFAULT_LIST_LIMIT, maxNum=_MAX_LIST_LIMIT),
        beforeID=mysqlCommon.toIntSafe(beforeID),
    )
    result: list[dict] = []
    for row in rows:
        seated, spectators = _live(liveCountsOf, _text(row, "roomCode"))
        result.append(
            roomOut(
                row,
                groupCode=groupCode,
                groupName=groupName,
                seatedCount=seated,
                spectatorCount=spectators,
            )
        )
    return result


def getByCode(
    loginID: str,
    roomCode: str,
    seatedCount: int = 0,
    spectatorCount: int = 0,
    viewerCounts: list[int] | None = None,
) -> dict:
    """凭码取房（04 §6 #28）：**不校验群成员**，但校验格式、存在、群状态、房间状态。

    已关闭房返回 `ROOM_CLOSED`（不是 404，04 §6）。
    """
    row = _loadRoomByCode(roomCode)
    _groupRow, isMember, groupCode, groupName = _roomContext(row, loginID)
    if _text(row, "roomStatus") == ROOM_CLOSED:
        raise RoomServiceError("ROOM_CLOSED")
    room = roomOut(
        row,
        groupCode=groupCode,
        groupName=groupName,
        seatedCount=seatedCount,
        spectatorCount=spectatorCount,
    )
    return {
        "room": room,
        "join": joinOut(
            row,
            isMember=isMember,
            seatedCount=seatedCount,
            spectatorCount=spectatorCount,
            viewerCounts=viewerCounts,
        ),
    }


def getRoom(
    loginID: str,
    roomID: int,
    isParticipant: bool = False,
    seatedCount: int = 0,
    spectatorCount: int = 0,
) -> dict:
    """房间详情（04 §6 #29）：群成员或房内参与者可读。"""
    row = _loadRoom(roomID)
    _groupRow, isMember, groupCode, groupName = _roomContext(row, loginID)
    if not isMember and not isParticipant:
        raise RoomServiceError("NOT_GROUP_MEMBER", "你不是这个群的成员，也不是这桌的参与者")
    gameRow = mysqlCommon.query_pk_game_current(roomID)
    currentGame = None
    if gameRow:
        currentGame = {
            "rec_id": _int(gameRow, "recID"),
            "game_status": _text(gameRow, "gameStatus"),
            "rule_family_code": _text(gameRow, "ruleFamilyCode"),
            "started_at": _iso(_text(gameRow, "startedYMDHMS")),
            "ended_at": _iso(_text(gameRow, "endedYMDHMS")) or None,
        }
    return {
        "room": roomOut(
            row,
            groupCode=groupCode,
            groupName=groupName,
            seatedCount=seatedCount,
            spectatorCount=spectatorCount,
        ),
        "current_game": currentGame,
    }


# ---------------------------------------------------------------- 收桌


def closeRoom(loginID: str, roomID: int, reason: str = "") -> dict:
    """收桌（04 §6 #30）：房主或房间所属群 OWNER/ADMIN，**不要求入座**；幂等。

    返回 `{"ok": True, "changed": bool, "room_code":..., "group_id":..., "room": roomOut}`；
    `changed=false` 表示房间本来就已关闭（此时不重复写审计、不重复广播）。
    """
    row = _loadRoom(roomID)
    groupID = _int(row, "groupID")
    _groupRow, _isMember, groupCode, groupName = _roomContext(row, loginID)
    isHost = _text(row, "hostLoginID") == loginID
    memberRow = mysqlCommon.query_pk_group_member(groupID, loginID) if loginID else {}
    canManage = _text(memberRow, "memberRole") in groupService.MANAGE_ROLES
    if not isHost and not canManage:
        raise RoomServiceError("FORBIDDEN", "只有房主、群主或群管理员可以收桌")

    if _text(row, "roomStatus") == ROOM_CLOSED:
        return {
            "ok": True,
            "changed": False,
            "room_code": _text(row, "roomCode"),
            "group_id": groupID,
            "room": roomOut(row, groupCode=groupCode, groupName=groupName),
        }

    now = misc.getTime()
    aborted = 0
    with mysqlCommon.transaction():
        affected = mysqlCommon.update_pk_room_status(
            roomID, ROOM_CLOSED, closedYMDHMS=now, operatorLoginID=loginID
        )
        if affected < 0:
            raise RoomServiceError("DB_WRITE_FAILED")
        for gameRow in mysqlCommon.query_pk_game_playing_by_room(roomID):
            if mysqlCommon.update_pk_game_status(_int(gameRow, "recID"), GAME_ABORTED, now) < 0:
                raise RoomServiceError("DB_WRITE_FAILED")
            aborted += 1
        _audit(
            groupID,
            loginID,
            ACTION_ROOM_CLOSE,
            str(roomID),
            {
                "roomCode": _text(row, "roomCode"),
                "reason": (reason or "").strip()[:200],
                "abortedGames": aborted,
                "asHost": isHost,
                "asManager": canManage,
            },
        )

    logger.info(
        "收桌 login=%s room=%s code=%s aborted=%s", loginID, roomID, _text(row, "roomCode"), aborted
    )
    return {
        "ok": True,
        "changed": True,
        "room_code": _text(row, "roomCode"),
        "group_id": groupID,
        "room": roomOut(_loadRoom(roomID), groupCode=groupCode, groupName=groupName),
    }


# ---------------------------------------------------------------- 聊天


def listMessages(
    loginID: str,
    roomID: int,
    isParticipant: bool = False,
    limit: int = DEFAULT_CHAT_LIMIT,
    beforeID: int = 0,
) -> list[dict]:
    """最近聊天（04 §6 #31）：群成员或房内参与者可读，按时间正序返回。"""
    row = _loadRoom(roomID)
    _groupRow, isMember, _groupCode, _groupName = _roomContext(row, loginID)
    if not isMember and not isParticipant:
        raise RoomServiceError("NOT_GROUP_MEMBER", "你不是这个群的成员，也不是这桌的参与者")
    rows = mysqlCommon.query_pk_room_message_list(
        roomID,
        limitNum=mysqlCommon.clampLimit(limit, default=DEFAULT_CHAT_LIMIT, maxNum=100),
        beforeID=mysqlCommon.toIntSafe(beforeID),
    )
    rows.reverse()
    return [messageOut(item) for item in rows]


def validateChatContent(content: str) -> str:
    """聊天内容统一校验（REST 与 WS 共用，04 §9.9）。"""
    text = (content or "").strip()
    if not text:
        raise RoomServiceError("CHAT_EMPTY")
    if len(text) > CHAT_MAX_LENGTH:
        raise RoomServiceError("CHAT_TOO_LONG")
    return text


def postMessage(loginID: str, roomID: int, content: str, isParticipant: bool = False) -> dict:
    """发一条聊天（04 §6 #32）：**房内参与者**（在座或观战）才能发；长度 1–200（04 §9.9）。"""
    row = _loadRoom(roomID)
    groupID = _int(row, "groupID")
    _groupRow, _isMember, _groupCode, _groupName = _roomContext(row, loginID)
    if not isParticipant:
        raise RoomServiceError("FORBIDDEN", "进桌之后才能发言")
    if _text(row, "roomStatus") == ROOM_CLOSED:
        raise RoomServiceError("ROOM_CLOSED")
    text = validateChatContent(content)
    now = misc.getTime()
    recID = mysqlCommon.insert_pk_room_message(
        mysqlCommon.PK_ROOM_MESSAGE_TABLE,
        {
            "roomID": roomID,
            "groupID": groupID,
            "loginID": loginID,
            "messageKind": "chat",
            "content": text,
            "createdYMDHMS": now,
            "regID": loginID,
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if recID <= 0:
        raise RoomServiceError("DB_WRITE_FAILED")
    return messageOut(
        {
            "recID": recID,
            "roomID": roomID,
            "loginID": loginID,
            "userName": _userName(loginID),
            "messageKind": "chat",
            "content": text,
            "createdYMDHMS": now,
        }
    )


# ---------------------------------------------------------------- WS 握手


def roomMetaByCode(loginID: str, roomCode: str) -> dict:
    """WS 握手用房间元信息（04 §9.1）：格式 → 存在 → 群状态 → 房间状态。

    **不要求群成员**（邀请码即凭证）；握手阶段只读，不写库、不改房态。
    失败抛 `RoomServiceError`，由 `main/ws.py` 映射成 4003/4004 关闭码。
    """
    row = _loadRoomByCode(roomCode)
    groupID = _int(row, "groupID")
    groupRow = mysqlCommon.query_pk_group_by_id(groupID) if groupID > 0 else {}
    if not groupRow:
        raise RoomServiceError("ROOM_NOT_FOUND", "房间所属好友群不存在")
    if (_text(groupRow, "groupStatus") or groupService.GROUP_ENABLED).upper() != groupService.GROUP_ENABLED:
        raise RoomServiceError("GROUP_DISABLED")
    if _text(row, "roomStatus") == ROOM_CLOSED:
        raise RoomServiceError("ROOM_CLOSED")

    memberRow = mysqlCommon.query_pk_group_member(groupID, loginID) if loginID else {}
    meta = metaOf(row)
    meta["group_code"] = _text(groupRow, "groupCode")
    meta["group_name"] = _text(groupRow, "groupName")
    meta["is_member"] = bool(memberRow) or _text(row, "hostLoginID") == loginID
    meta["member_role"] = _text(memberRow, "memberRole")
    return meta
