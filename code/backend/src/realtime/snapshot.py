"""逐连接快照：`state.snapshot` / `room.welcome` 的唯一拼装入口（04 §9.4、§9.6）。

原则：
  - **逐连接生成**：本人座位与观战目标的手牌明文，其余座位只给 `hand_count`；
    观战未选目标时 `hand=[]`、`legal.actions=[]`（04 §9.8）；
  - 引擎接入后（S8）手牌张数、亮牌计数、本局/本场分、牌河、合法动作都取自
    `engine.public_state(viewer_seat)`；无引擎时按 04 §9.6 的形状留空而不是缺字段
    （协议只增不删）；
  - 快照只读 actor 的公有属性，不改房态（调用方已持锁）；
  - `deadline` 只由 `RoomActor.currentDeadline()` 给出：限时关闭时恒 `null`，
    且服务端不建计时器（07 §0.5）。
"""

from __future__ import annotations

__all__ = ["SNAPSHOT_SCHEMA_VERSION", "buildSnapshot", "roomView", "seatView", "welcomePayload"]

# 快照结构版本（03 §6.1）：字段增减都要 +1
# v2（S10）：新增 `trump` / `score`，并把 `level_no` / `trump_mode` / `trump_suit` /
# `teams` / `bottom` 接到引擎的 TRUMP 上下文（升级(双扣) 无主局 `trump_suit=null`）
# v3（S11）：新增 `wild`（掼蛋逢人配口径），`tribute` 接到引擎的贡牌阶段；
# `seats[].team_no` 改由引擎座位上下文给出（掼蛋固定对家）
# v4（I3）：新增 `exposed`（按席位摊开的已公开牌面：已打出 / 已收 / 分牌归属），
# 供桌面四方位摊牌区与重连补齐使用（05 §4.5.5）
# v5（U3）：新增 `last_trick`（最近一墩已结算的公开牌面：`trick_no/lead_seat/
# `winner_seat/winner_team_no/points/plays[{seat,cards}]/passed[seat]`），供牌桌
# 「只显示最后一轮」与刷新/重连补齐；`exposed` 保留不删（04 §9.6、05 §4.5.5）
# v6（U7）：新增 `bid`（升级(双扣)亮主窗口：`open/seats/submitted/pending/bids/deadline`），
# BID 阶段 `turn=null`、`legal` 按未提交座位下发；`last_trick` 等旧字段保留不删
# v7（v0.3.3）：`legal.actions` 新增「任选 N 张」出牌动作（`cards=[]` + `count=N`），
# 用于升级(双扣)完全缺门跟牌时放开整手牌选择；旧动作形状不变
# v8（v0.3.6）：`seats[]` 透传引擎的 `rank` / `report`（掼蛋本局名次与报牌，
# 供「已出完」标记/报牌徽标）；`trick` 增加 `relay_seat`（掼蛋接风领出座位，
# 刷新/重连后仍能显示「xx 接风」）；均为只增字段
SNAPSHOT_SCHEMA_VERSION = 8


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
        "can_pick_seat": actor.canPickSeat(loginID),
        "can_spectate": bool(actor.spectate_allow) and actor.player_count() >= 4,
        "chat": chat,
    }


def seatView(actor, seat: int, lookSeat: int | None, engineSeats: list | None = None) -> dict:
    """单个座位：占位是否、昵称、准备/在线、观战人数、手牌张数、亮牌计数、累计分。

    引擎接入后（S8）手牌张数/亮牌计数/本局与本场分来自 `engine.public_state()`：
    `reveal` 只给「明亮几张 / 暗亮几张」，暗亮永不泄露牌面（07 §2.5.1）。
    """
    info = engineSeats[seat] if engineSeats and seat < len(engineSeats) else {}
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
            "bright_cards": [],
            "round_score": 0,
            "total_score": 0,
            "rank": 0,
            "report": False,
            "spectator_count": 0,
        }
    return {
        "seat": seat,
        "occupied": True,
        "login_id": slot.login_id,
        "display_name": slot.display_name,
        "is_host": slot.login_id == actor.host_login_id,
        "is_guest": bool(slot.is_guest),
        "team_no": int(info.get("team_no") or 0),
        "ready": slot.login_id in actor.ready,
        "connected": bool(slot.connected),
        "hand_count": int(info.get("hand_count") or 0),
        "reveal": dict(info.get("reveal") or {"bright": 0, "dim": 0}),
        "bright_cards": list(info.get("bright_cards") or []),
        "round_score": int(info.get("round_score") or 0),
        "total_score": int(info.get("total_score") or 0),
        # 掼蛋：1=上游/2=二游/3=三游/4=下游，0=未出完；report=是否已报牌
        "rank": int(info.get("rank") or 0),
        "report": bool(info.get("report")),
        "spectator_count": actor.viewerCountOf(slot.login_id),
    }


def buildSnapshot(actor, viewerSeat: int | None, viewerLoginID: str = "") -> dict:
    """`state.snapshot`（04 §9.6）：`viewerSeat=None` 表示观战连接。"""
    spectate = None if viewerSeat is not None else actor.spectateOf(viewerLoginID)
    lookSeat = viewerSeat if viewerSeat is not None else (spectate or {}).get("target_seat")
    viewerIsMember = not actor.isGuest(viewerLoginID)

    engine = getattr(actor, "engine", None)
    engineState = engine.public_state(lookSeat) if engine is not None else None
    engineSeats = (engineState or {}).get("seats") if engineState else None
    # 观战连接恒为 []（04 §9.6「legal.actions 恒为服务端判定结果」）
    if viewerSeat is None:
        legal = {"actions": []}
    else:
        legal = (engineState or {}).get("legal") or {"actions": []}

    return {
        "room": roomView(actor),
        "self_seat": viewerSeat,
        "can_pick_seat": actor.canPickSeat(viewerLoginID),
        "viewer": {
            "is_host": bool(viewerLoginID) and viewerLoginID == actor.host_login_id,
            "is_guest": not viewerIsMember,
            "member_role": actor.roleOf(viewerLoginID) if viewerIsMember else "",
            "can_end_game": actor.canEndRoom(viewerLoginID),
        },
        "spectate": spectate,
        "seats": [seatView(actor, seat, lookSeat, engineSeats) for seat in range(4)],
        "status": actor.status,
        # 引擎未接入时轮次/阶段/牌河一律留形状、不给值（协议只增不删）
        "round_no": int((engineState or {}).get("round_no") or 0),
        "phase": (engineState or {}).get("phase")
        or ("waiting" if actor.status == "waiting" else actor.status),
        "sub_phase": (engineState or {}).get("sub_phase"),
        "turn": (engineState or {}).get("turn"),
        # 升级(双扣) 的 TRUMP 上下文：`trump_suit` 为 null 即无主局（07 §1.2、04 §9.6）
        "level_no": int((engineState or {}).get("level_no") or 0),
        "trump_mode": (engineState or {}).get("trump_mode"),
        "trump_suit": (engineState or {}).get("trump_suit"),
        "trump": (engineState or {}).get("trump"),
        "teams": list((engineState or {}).get("teams") or []),
        "hand": list((engineState or {}).get("hand") or []),
        "legal": legal,
        "trick": (engineState or {}).get("trick"),
        # 最近一墩已结算的公开牌面（04 §9.6，U3）：无已完成墩时为 null
        "last_trick": (engineState or {}).get("last_trick"),
        # 升级(双扣)亮主窗口（04 §9.6，U7）：仅 BID 阶段非空，其余阶段与其它族为 null
        "bid": (engineState or {}).get("bid"),
        # 按席位摊开的已公开牌面（05 §4.5.5）：已打出 / 已收 / 分牌归属
        "exposed": (engineState or {}).get("exposed"),
        "bottom": (engineState or {}).get("bottom"),
        "score": (engineState or {}).get("score"),
        # 掼蛋逢人配口径（05 §4.5.2：级牌 + 红桃级牌），其余族为 null
        "wild": (engineState or {}).get("wild"),
        "tribute": (engineState or {}).get("tribute"),
        "reveal": (engineState or {}).get("reveal"),
        "deadline": actor.currentDeadline(),
        "last_seq": actor.seq,
        # 任务书沿用的是 camelCase 的 lastSeq（00 §4.4）；两处同名同值，前端任取其一
        "lastSeq": actor.seq,
        "paused": {"paused": False, "by_seat": None, "note": None},
        "result": (engineState or {}).get("result") or actor.last_result,
        "game": (
            {
                "game_id": int(getattr(actor, "game_id", 0) or 0),
                "round_no": int((engineState or {}).get("round_no") or 0),
                "match": (engineState or {}).get("match"),
                "finished": bool((engineState or {}).get("finished")),
            }
            if engineState
            else None
        ),
        "schemaVersion": SNAPSHOT_SCHEMA_VERSION,
    }
