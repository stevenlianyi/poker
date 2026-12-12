"""逐连接快照：`state.snapshot` / `room.welcome` 的唯一拼装入口（04 §9.4、§9.6）。

原则：
  - **逐连接生成**：本人座位与观战目标的手牌明文，其余座位只给 `hand_count`；
    观战未选目标时 `hand=[]`、`legal.actions=[]`（04 §9.8）；
  - S6 无引擎：`game` 为 null、`legal.actions=[]`、座位只给 `hand_count`，
    轮次/牌河/底牌等字段按 04 §9.6 的形状留空而不是缺字段（协议只增不删）；
  - 快照只读 actor 的公有属性，不改房态（调用方已持锁）；
  - `deadline` 只由 `RoomActor.currentDeadline()` 给出：限时关闭时恒 `null`，
    且服务端不建计时器（07 §0.5）。
"""

from __future__ import annotations

__all__ = ["SNAPSHOT_SCHEMA_VERSION", "buildSnapshot", "roomView", "seatView", "welcomePayload"]

# 快照结构版本（03 §6.1）：字段增减都要 +1
SNAPSHOT_SCHEMA_VERSION = 1


def _ruleBrief(actor) -> dict:
    """规则摘要：从冻结快照的 `params` 里取标量项 + 本场出牌限时（04 §9.6）。"""
    params = (actor.rule_snapshot or {}).get("params")
    brief: dict = {}
    if isinstance(params, dict):
        for key, value in params.items():
            if isinstance(value, (str, int, float, bool)):
                brief[key] = value
    brief["turn_timeout"] = actor.turnTimeoutView()
    return brief


def roomView(actor) -> dict:
    """`room` 段（欢迎包与快照共用，04 §9.4 / §9.6）。"""
    return {
        "room_code": actor.code,
        "room_name": actor.name,
        "host_login_id": actor.host_login_id,
        "group_code": actor.group_code,
        "group_name": actor.group_name,
        "rule_family_code": actor.rule_family_code,
        "rule_family_name": actor.rule_family_name,
        "rule_name": actor.template_name,
        "rule_brief": _ruleBrief(actor),
        "guest_allow": bool(actor.guest_allow),
        "spectate_allow": bool(actor.spectate_allow),
        "seated_count": actor.player_count(),
        "spectator_count": actor.spectator_count(),
        "seat_viewer_counts": actor.spectator_counts(),
    }


def welcomePayload(actor, loginID: str, chat: list[dict]) -> dict:
    """`room.welcome`（04 §9.4）：握手成功后**先于** `state.snapshot` 下发。"""
    return {
        "room": roomView(actor),
        "self_seat": actor.seat_of_login(loginID),
        "can_spectate": bool(actor.spectate_allow) and actor.player_count() >= 4,
        "chat": chat,
    }


def seatView(actor, seat: int, lookSeat: int | None) -> dict:
    """单个座位：占位是否、昵称、准备/在线、观战人数、手牌张数。

    `lookSeat` 在 S6 只影响将来的手牌明文：无引擎时所有座位 `hand_count=0`、
    没有 `hand` 字段（手牌是顶层字段，只对本人/观战目标填充）。
    """
    slot = actor.slots[seat]
    if slot is None:
        return {
            "seat": seat,
            "occupied": False,
            "login_id": None,
            "display_name": "",
            "is_host": False,
            "is_guest": False,
            "team_no": None,
            "ready": False,
            "connected": False,
            "hand_count": 0,
            "reveal": {"bright": 0, "dim": 0},
            "round_score": 0,
            "total_score": 0,
            "spectator_count": 0,
        }
    return {
        "seat": seat,
        "occupied": True,
        "login_id": slot.login_id,
        "display_name": slot.display_name,
        "is_host": slot.login_id == actor.host_login_id,
        "is_guest": bool(slot.is_guest),
        "team_no": None,
        "ready": slot.login_id in actor.ready,
        "connected": bool(slot.connected),
        "hand_count": 0,
        "reveal": {"bright": 0, "dim": 0},
        "round_score": 0,
        "total_score": 0,
        "spectator_count": actor.viewerCountOf(slot.login_id),
    }


def buildSnapshot(actor, viewerSeat: int | None, viewerLoginID: str = "") -> dict:
    """`state.snapshot`（04 §9.6）：`viewerSeat=None` 表示观战连接。"""
    spectate = None if viewerSeat is not None else actor.spectateOf(viewerLoginID)
    lookSeat = viewerSeat if viewerSeat is not None else (spectate or {}).get("target_seat")
    viewerIsMember = not actor.isGuest(viewerLoginID)

    return {
        "room": roomView(actor),
        "self_seat": viewerSeat,
        "viewer": {
            "is_host": bool(viewerLoginID) and viewerLoginID == actor.host_login_id,
            "is_guest": not viewerIsMember,
            "member_role": actor.roleOf(viewerLoginID) if viewerIsMember else "",
            "can_end_game": actor.canEndRoom(viewerLoginID),
        },
        "spectate": spectate,
        "seats": [seatView(actor, seat, lookSeat) for seat in range(4)],
        "status": actor.status,
        # 无引擎时轮次/阶段/牌河一律留形状、不给值（协议只增不删）
        "round_no": 0,
        "phase": "waiting" if actor.status == "waiting" else actor.status,
        "sub_phase": None,
        "turn": None,
        "level_no": 0,
        "trump_mode": None,
        "trump_suit": None,
        "teams": [],
        "hand": [],
        "legal": {"actions": []},
        "trick": None,
        "bottom": None,
        "tribute": None,
        "reveal": None,
        "deadline": actor.currentDeadline(),
        "last_seq": actor.seq,
        # 任务书沿用的是 camelCase 的 lastSeq（00 §4.4）；两处同名同值，前端任取其一
        "lastSeq": actor.seq,
        "paused": {"paused": False, "by_seat": None, "note": None},
        "result": actor.last_result,
        "game": None,
        "schemaVersion": SNAPSHOT_SCHEMA_VERSION,
    }
