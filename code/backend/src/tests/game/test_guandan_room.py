"""掼蛋接入 RoomActor 的端到端用例（04 §9.3–§9.6；S11 验收「一场掼蛋过 A」）。

不连数据库：把 `realtime/persist.py` 的写入函数替换成记录器，验证
`game.start → 贡牌（第 2 局起）→ 出牌/过 → event.round_settled → pk_game_round/pk_game_player`
这条链路的调用与数据形状。
"""

from __future__ import annotations

import asyncio

import pytest
from starlette.websockets import WebSocketDisconnect

from realtime import persist
from realtime.room import RoomActor
from realtime.snapshot import buildSnapshot, seatView
from tests.game.guandanFixture import snapshotOf


class FakeConn:
    """最小 WebSocket 替身：只记录服务端下发的信封。"""

    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.messages.append(message)

    def lastCode(self) -> str:
        for item in reversed(self.messages):
            if item.get("type") == "error":
                return str((item.get("data") or {}).get("code") or "")
        return ""


def _actor(**overrides) -> RoomActor:
    actor = RoomActor(
        room_id=43,
        room_code="528916",
        room_name="掼蛋测试",
        host_login_id="u0",
        group_id=8,
        group_code="lianjia",
        group_name="周末牌局",
        rule_family_code="guandan",
        rule_family_name="掼蛋",
        template_id=3,
        template_name="掼蛋·标准",
        rule_snapshot=snapshotOf(**overrides),
    )
    actor.connMessages = {}
    for seat in range(4):
        loginID = f"u{seat}"
        actor.remember(loginID, f"玩家{seat}")
        actor.takeSeat(loginID, seat)
        actor.ready.add(loginID)
        conn = FakeConn()
        actor.attach(loginID, conn)
        actor.connMessages[loginID] = conn
    return actor


@pytest.fixture
def recorded(monkeypatch):
    calls = {
        "rounds": [],
        "players": [],
        "finished": [],
        "closed": [],
        "started": [],
        "states": [],
    }

    def _start(*args, **kwargs):
        calls["started"].append((args, kwargs))
        return 200

    monkeypatch.setattr(persist, "start_game", _start)
    monkeypatch.setattr(persist, "mark_room_playing", lambda *a, **k: 1)
    monkeypatch.setattr(persist, "save_round", lambda *a, **k: calls["rounds"].append((a, k)) or 1)
    monkeypatch.setattr(
        persist, "save_player_totals", lambda *a, **k: calls["players"].append((a, k)) or 4
    )
    monkeypatch.setattr(
        persist, "update_game_state", lambda *a, **k: calls["states"].append((a, k)) or 1
    )
    monkeypatch.setattr(persist, "finish_game", lambda *a, **k: calls["finished"].append((a, k)) or 1)
    monkeypatch.setattr(persist, "close_room", lambda *a, **k: calls["closed"].append((a, k)) or 1)
    return calls


async def _playOneRound(actor: RoomActor, maxSteps: int = 1200) -> None:
    """自动打完当前局（每一步都经 `game.action` 入口）。"""
    steps = 0
    while actor.status == "playing":
        steps += 1
        assert steps < maxSteps, "一局不应该超过 4×27 手 + 贡牌"
        seat = actor.engine.currentTurn()
        actions = actor.engine.legal_actions(seat)["actions"]
        assert actions, f"座位 {seat} 没有合法动作（phase={actor.engine.phase}）"
        pick = next((item for item in actions if item["action"] == "play"), None)
        if pick is None:
            pick = next(
                item
                for item in actions
                if item["action"] in ("pass", "tribute", "return_tribute")
            )
        await actor.handle(
            f"u{seat}",
            {
                "type": "game.action",
                "data": {"action": pick["action"], "cards": pick.get("cards") or []},
            },
        )


def test_start_deals_and_hides_hands(recorded) -> None:
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})

    asyncio.run(run())

    assert actor.status == "playing"
    assert actor.game_id == 200
    snapshot = buildSnapshot(actor, 0, "u0")
    assert snapshot["phase"] == "play"
    assert snapshot["round_no"] == 1
    assert len(snapshot["hand"]) == 27
    assert [seat["hand_count"] for seat in snapshot["seats"]] == [27, 27, 27, 27]
    assert [seat["rank"] for seat in snapshot["seats"]] == [0, 0, 0, 0]
    assert [seat["report"] for seat in snapshot["seats"]] == [False, False, False, False]
    assert snapshot["level_no"] == 2
    assert snapshot["wild"] == {
        "suit": "H",
        "rank": 15,
        "label": "♥2",
        "desc": "逢人配（红桃级牌）",
    }
    assert snapshot["tribute"] is None
    assert [seat["team_no"] for seat in snapshot["seats"]] == [0, 1, 0, 1]

    other = buildSnapshot(actor, 1, "u1")
    assert other["hand"] != snapshot["hand"]
    spectator = buildSnapshot(actor, None, "viewer")
    assert spectator["hand"] == []
    assert spectator["legal"] == {"actions": []}


def test_seat_view_passes_rank_and_report_from_engine() -> None:
    """快照席位必须透传 rank/report（否则「已出完·上游」与报牌徽标永远不显示）。"""
    actor = _actor()
    try:
        info = [
            {
                "hand_count": 0,
                "rank": 1,
                "report": False,
                "team_no": 0,
                "round_score": 0,
                "total_score": 2,
                "reveal": {"bright": 0, "dim": 0},
                "bright_cards": [],
            }
        ]
        view = seatView(actor, 0, 0, info)
        assert view["rank"] == 1 and view["report"] is False
        assert view["hand_count"] == 0 and view["occupied"] is True
    finally:
        actor.dispose()


def test_round_plays_and_persists(recorded) -> None:
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)

    asyncio.run(run())

    assert actor.status == "settled"
    assert len(recorded["rounds"]) == 1
    args, _kwargs = recorded["rounds"][0]
    gameID, groupID, settlement, events = args
    assert (gameID, groupID) == (200, 8)
    assert settlement["round_no"] == 1
    assert settlement["score_unit"] == "level"
    assert len(settlement["score_delta"]) == 4
    detail = settlement["detail"]
    assert detail["level_no"] == 2
    assert sorted(detail["ranks"]) == [0, 1, 2, 3]
    assert detail["ace"]["passed"] is False
    assert detail["trump_suit"] is None

    assert events, "eventsJson 不能为空"
    for entry in events:
        assert set(entry) == {"seq", "seat", "action", "cards", "ts"}
    assert [entry["seq"] for entry in events] == sorted(entry["seq"] for entry in events)

    players = recorded["players"][0][0][2]
    assert [row["seat"] for row in players] == [0, 1, 2, 3]
    assert [row["team_no"] for row in players] == [0, 1, 0, 1]
    assert [row["total_score"] for row in players] == actor.engine.session.totals
    assert sorted(row["final_rank"] for row in players) == [1, 2, 3, 4]


def test_event_log_contains_settlement_and_ace_result(recorded, monkeypatch) -> None:
    monkeypatch.setattr("realtime.room.EVENT_BUFFER_SIZE", 4000)
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)

    asyncio.run(run())

    types = [item["type"] for item in actor._events]
    for expected in (
        "event.dealt",
        "event.played",
        "event.passed",
        "event.trick_settled",
        "event.round_settled",
        "event.ace_result",
    ):
        assert expected in types


def test_second_round_opens_tribute(recorded) -> None:
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)
        assert actor.status == "settled"
        await actor.handle("u0", {"type": "game.next", "data": {}})
        assert actor.status == "playing"
        assert actor.engine.round.round_no == 2
        plan = actor.engine.round.tribute
        snapshot = buildSnapshot(actor, 0, "u0")
        if plan.pairs and not plan.resisted:
            assert snapshot["phase"] == "tribute"
            assert snapshot["tribute"] is not None
            assert snapshot["tribute"]["mode"] in ("single", "double")
            assert snapshot["tribute"]["open"] is True
        await _playOneRound(actor)

    asyncio.run(run())

    assert len(recorded["rounds"]) == 2
    round2 = recorded["rounds"][1][0][2]
    assert round2["round_no"] == 2
    assert round2["detail"]["tribute"] is not None


def test_pass_ace_finishes_match_and_closes_room(recorded) -> None:
    """打 A：头游 + 队友非末游 → 过 A，整场结束并收桌（07 §3.7）。"""
    actor = _actor(level_start=14, reset_after_three_ace_fail=False)

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        for _ in range(20):
            await _playOneRound(actor)
            if actor.engine.is_finished():
                break
            await actor.handle("u0", {"type": "game.next", "data": {}})

    asyncio.run(run())

    assert actor.engine.is_finished() is True
    assert actor.engine.settlement()["match_end_reason"] == "pass_ace"
    assert actor.closed is True
    assert actor.status == "closed"
    assert len(recorded["finished"]) == 1
    assert len(recorded["closed"]) == 1
    types = [item["type"] for item in actor._events]
    assert "event.game_finished" in types
    assert "event.room_closed" in types


class BrokenConn:
    """send_json 抛 Starlette WebSocketDisconnect 的连接替身（与线上断线广播异常同款）。"""

    async def send_json(self, message: dict) -> None:
        raise WebSocketDisconnect(code=1006)


def test_broken_connection_does_not_abort_broadcast() -> None:
    """一条坏连接不能中断对其余玩家的广播/快照（v0.3.4 线上 10:28 日志异常回归）。"""
    actor = _actor()
    try:
        actor.conns["u0"] = [BrokenConn()]
        before = {
            login: len(conn.messages)
            for login, conn in actor.connMessages.items()
            if login != "u0"
        }

        async def run() -> None:
            await actor.pushAll()
            await actor.emit("event.ready_changed", {"seat": 0, "ready": True})

        asyncio.run(run())

        assert "u0" not in actor.conns
        for login, count in before.items():
            messages = actor.connMessages[login].messages
            assert len(messages) == count + 2
            assert messages[-2]["type"] == "state.snapshot"
            assert messages[-1]["type"] == "event.ready_changed"
    finally:
        actor.dispose()
