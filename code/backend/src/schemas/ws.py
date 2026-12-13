"""WebSocket 信封与错误码（04 §9.2、§10.2）。

信封固定：

    {"v":1,"type":"event.played","seq":128,"ts":1792900000,"data":{...}}

职责边界（01 §2）：
  - 本文件只做**形状**：解析上行信封、拼装下行信封、关闭码与 WS 错误文案；
  - 不判断业务合法性（座位、轮次、权限一律在 `realtime/room.py`）；
  - `seq` 由 `RoomActor` 的房间级计数器分配，本文件的 `make_message` 只负责把它放进信封。

错误码口径：
  - 04 §10.2 的 code **只增不改**；S6 新增 `SEAT_TAKEN` / `SEAT_INVALID` /
    `NO_ENGINE` / `INVITE_CODE_FORMAT` 之外的三条座位类错误（04 允许新增 code，
    不允许改既有 code 的含义）；
  - `error.message` 直接给前端展示，不得包含内部细节。
"""

from __future__ import annotations

import time

__all__ = [
    "CLOSE_BAD_VERSION",
    "CLOSE_FORBIDDEN",
    "CLOSE_ROOM_NOT_FOUND",
    "CLOSE_SPECTATE_FULL",
    "CLOSE_UNAUTHORIZED",
    "PROTOCOL_VERSION",
    "WS_ERROR_TABLE",
    "make_message",
    "parse_envelope",
    "ws_error",
    "ws_message_of",
]

# 协议版本（04 §1、§9.2）：首版无历史包袱，`v != 1` 直接 BAD_VERSION
PROTOCOL_VERSION = 1

# 握手/协议关闭码（04 §9.1、§10.2）
CLOSE_UNAUTHORIZED = 4001
CLOSE_BAD_VERSION = 4002
CLOSE_FORBIDDEN = 4003
CLOSE_ROOM_NOT_FOUND = 4004
CLOSE_SPECTATE_FULL = 4005

# code -> 中文提示（04 §10.2 逐条对齐；S6 新增项追加在末尾）
WS_ERROR_TABLE: dict[str, str] = {
    "UNAUTHORIZED": "登录已失效，请重新登录",
    "BAD_VERSION": "客户端版本与服务器不一致，请刷新页面",
    "GROUP_DISABLED": "该好友群已停用",
    "ROOM_NOT_FOUND": "房间不存在",
    "ROOM_CLOSED": "房间已经关闭",
    "ROOM_SPECTATE_FULL": "围观人数已满，无法进入",
    "INVITE_CODE_FORMAT": "邀请码必须是 6 位数字（首位不为 0）",
    "BAD_MESSAGE": "消息格式不对",
    "UNKNOWN_TYPE": "不认识的消息类型",
    "NO_SEAT": "你在观战，不能执行座位操作",
    "NOT_HOST": "只有房主可以操作",
    "FORBIDDEN": "没有权限执行该操作",
    "PLAYING": "牌局进行中，不能执行该操作",
    "NOT_ENOUGH": "人数不足，需要 4 位玩家",
    "NOT_READY": "还有玩家没有准备",
    "NOT_STARTED": "牌局尚未开始",
    "NOT_SETTLED": "本局尚未结算",
    "NOT_YOUR_TURN": "还没轮到你",
    "BAD_ACTION": "动作非法",
    "PASS_NOT_ALLOWED": "这个玩法没有「过」",
    "NOT_IN_HAND": "牌不在手牌中",
    "WRONG_CARD_COUNT": "出牌张数不对",
    "ILLEGAL_PLAY": "牌型或大小不合法",
    "BAD_REVEAL": "亮牌不合法",
    "REVEAL_CLOSED": "亮牌阶段已结束",
    "BAD_BURY": "扣底不合法",
    "BAD_TRUMP": "亮主/反主不合法",
    "TRIBUTE_NOT_ACTIVE": "当前不是贡牌阶段",
    "BAD_TRIBUTE": "贡牌/还贡不合法",
    "SPECTATE_TARGET_INVALID": "观战目标座位无人",
    "SPECTATE_TARGET_FULL": "该玩家围观人数已满",
    "SPECTATE_NOT_ALLOWED": "在座玩家不能观战",
    "CHAT_EMPTY": "消息不能为空",
    "CHAT_TOO_LONG": "消息最多 200 字",
    "CHAT_TOO_FAST": "发送太快，请稍后再试",
    "DB_WRITE_FAILED": "数据保存失败，请重试",
    "INTERNAL": "服务端处理出错，请重试",
    # ---- S6 新增（只增不改）----
    "SEAT_TAKEN": "这个座位已经有人了",
    "SEAT_INVALID": "座位号必须是 0–3",
    "SEAT_NOT_SELECTABLE": "只有第二、第三位入座的玩家可以在开局前换座",
    "NO_ENGINE": "该玩法引擎尚未接入，暂时不能出牌",
    "ROOM_LIMIT_REACHED": "当前牌桌数量已达上限，请稍后再试",
    "ROOM_GUEST_FORBIDDEN": "该牌桌不接待客队",
    "RULE_ENGINE_NOT_READY": "该玩法引擎尚未就绪",
    "RULE_TURN_TIMEOUT_INVALID": "出牌限时必须在 10–120 秒之间",
    "CLOSE_FAILED": "关房失败，请在大厅重试",
}


def ws_message_of(code: str, message: str = "") -> str:
    """错误文案：调用方可覆盖，未覆盖时取 04 §10.2 的冻结文案。"""
    return (message or "").strip() or WS_ERROR_TABLE.get(code, "服务端处理出错，请重试")


def make_message(msg_type: str, data: dict | None = None, seq: int | None = None) -> dict:
    """拼装下行信封（04 §9.2）。

    `seq` 由 RoomActor 分配；握手阶段的 `room.welcome` 也带 seq，保证客户端
    拿到的最后一个 seq 与后续 `state.delta` 的起点对得上。
    """
    payload: dict = {
        "v": PROTOCOL_VERSION,
        "type": msg_type,
        "ts": int(time.time()),
        "data": data if data is not None else {},
    }
    if seq is not None:
        payload["seq"] = int(seq)
    return payload


def ws_error(code: str, message: str = "") -> dict:
    """`error` 消息（04 §9.4）：`{code, message}`，message 可直接展示。"""
    return make_message("error", {"code": code, "message": ws_message_of(code, message)})


def parse_envelope(raw) -> dict | None:
    """解析上行信封：非法 JSON / 缺 `type` → None（由调用方回 BAD_MESSAGE）。

    这里**不做** `v != 1` 判定：由调用方回 `BAD_VERSION` 并关闭 4002（04 §9.2），
    否则「版本不对」会被降级成「格式不对」，排障时看不出原因。
    """
    if not isinstance(raw, dict):
        return None
    msg_type = raw.get("type")
    if not isinstance(msg_type, str) or not msg_type.strip():
        return None
    if len(msg_type) > 64:
        return None
    data = raw.get("data")
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return None
    try:
        version = int(raw.get("v", PROTOCOL_VERSION) or PROTOCOL_VERSION)
    except (TypeError, ValueError):
        version = -1
    seq = raw.get("seq")
    try:
        seq = int(seq) if seq is not None else None
    except (TypeError, ValueError):
        seq = None
    return {
        "v": version,
        "type": msg_type.strip(),
        "seq": seq,
        "data": data,
    }
