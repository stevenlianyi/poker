"""升级(双扣) 接入 RoomActor 的端到端用例（04 §9.3–§9.6；S10 验收「一局可经 WS 完整打完并落库」）。

不连数据库：把 `realtime/persist.py` 的写入函数替换成记录器，验证
`game.start → 亮主/扣底/出牌 … → event.round_settled → pk_game_round/pk_game_player`
这条链路的调用与数据形状。
"""

from __future__ import annotations

import asyncio

import pytest

from realtime import persist
from realtime.room import RoomActor
from realtime.snapshot import buildSnapshot
from tests.game.shuangkouFixture import snapshotOf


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
        room_id=42,
        room_code="528915",
        room_name="双扣测试",
        host_login_id="u0",
        group_id=8,
        group_code="lianjia",
        group_name="周末牌局",
        rule_family_code="shuangkou",
        rule_family_name="升级(双扣)",
        template_id=2,
        template_name="升级(双扣)·标准 2 副",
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
    calls = {"rounds": [], "players": [], "finished": [], "closed": [], "started": [], "states": []}

    def _start(*args, **kwargs):
        calls["started"].append((args, kwargs))
        return 100

    def _save_round(*args, **kwargs):
        calls["rounds"].append((args, kwargs))
        return 1

    def _save_players(*args, **kwargs):
        calls["players"].append((args, kwargs))
        return 4

    def _finish(*args, **kwargs):
        calls["finished"].append((args, kwargs))
        return 1

    def _close(*args, **kwargs):
        calls["closed"].append((args, kwargs))
        return 1

    def _update_state(*args, **kwargs):
        calls["states"].append((args, kwargs))
        return 1

    monkeypatch.setattr(persist, "start_game", _start)
    monkeypatch.setattr(persist, "mark_room_playing", lambda *a, **k: 1)
    monkeypatch.setattr(persist, "save_round", _save_round)
    monkeypatch.setattr(persist, "save_player_totals", _save_players)
    monkeypatch.setattr(persist, "update_game_state", _update_state)
    monkeypatch.setattr(persist, "finish_game", _finish)
    monkeypatch.setattr(persist, "close_room", _close)
    return calls


async def _playOneRound(actor: RoomActor, maxSteps: int = 600) -> None:
    """自动打完当前局（每一步都经 `game.action` 入口）。"""
    while actor.status == "playing":
        seat = actor.engine.currentTurn()
        phase = actor.engine.phase
        if phase == "BID":
            options = actor.engine.legal_actions(seat)["actions"]
            pick = next((item for item in options if item["cards"]), options[-1])
        elif phase == "BOTTOM":
            size = actor.engine.round.bottom_size
            hand = sorted(
                actor.engine.round.hands[seat], key=lambda card: (card.rank, card.id)
            )
            pick = {"action": "bury_bottom", "cards": [card.id for card in hand[:size]]}
        else:
            pick = actor.engine.legal_actions(seat)["actions"][0]
            pick = {"action": "play", "cards": pick["cards"]}
        await actor.handle(
            f"u{seat}", {"type": "game.action", "data": {"action": pick["action"], "cards": pick["cards"]}}
        )
        maxSteps -= 1
        assert maxSteps > 0, "一局不应该超过 4×25 手 + 亮主/扣底"


def test_room_start_reaches_bid_and_hides_hands(recorded) -> None:
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})

    asyncio.run(run())

    assert actor.status == "playing"
    assert actor.game_id == 100
    assert actor.engine.phase == "BID"
    snapshot = buildSnapshot(actor, 0, "u0")
    assert snapshot["phase"] == "bid"
    assert snapshot["round_no"] == 1
    assert len(snapshot["hand"]) == 25
    assert [seat["hand_count"] for seat in snapshot["seats"]] == [25, 25, 25, 25]
    assert snapshot["level_no"] == 2
    assert snapshot["bottom"]["count"] == 8

    other = buildSnapshot(actor, 1, "u1")
    assert other["hand"] != snapshot["hand"]
    spectator = buildSnapshot(actor, None, "viewer")
    assert spectator["hand"] == []
    assert spectator["legal"] == {"actions": []}


def test_round_plays_and_persists(recorded) -> None:
    """一局打完：写 pk_game_round（含事件日志）+ pk_game_player 累计 + pk_game 进度。"""
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)

    asyncio.run(run())

    assert actor.status == "settled"
    assert len(recorded["rounds"]) == 1
    args, _kwargs = recorded["rounds"][0]
    gameID, groupID, settlement, events = args
    assert (gameID, groupID) == (100, 8)
    assert settlement["round_no"] == 1
    assert settlement["score_unit"] == "level"
    assert len(settlement["score_delta"]) == 4
    detail = settlement["detail"]
    assert detail["level_no"] == 2
    assert detail["trump_mode"] in ("suit", "noTrump")
    assert detail["bottom"]["count"] == 8
    assert detail["total"] == detail["defender_points"] + detail["squeeze"]["score"]
    assert detail["next_dealer_seat"] in range(4)

    assert events, "eventsJson 不能为空"
    for entry in events:
        assert set(entry) == {"seq", "seat", "action", "cards", "ts"}
    assert [entry["seq"] for entry in events] == sorted(entry["seq"] for entry in events)

    players = recorded["players"][0][0][2]
    assert [row["seat"] for row in players] == [0, 1, 2, 3]
    assert [row["team_no"] for row in players] == [0, 1, 0, 1]
    assert [row["total_score"] for row in players] == actor.engine.session.totals
    assert all(row["total_score"] >= 2 for row in players)
    assert sorted(row["final_rank"] for row in players) == [1, 2, 3, 4]

    state = recorded["states"][0][0][1]
    assert state["round_no"] == 1
    assert state["level_no"] == actor.engine.session.currentLevel()
    assert len(state["teams"]) == 2


def test_event_log_contains_bid_and_bottom(recorded, monkeypatch) -> None:
    # 一局 100 手会产生 200+ 事件，放大环形缓冲才能看到开头的发牌/亮主事件
    monkeypatch.setattr("realtime.room.EVENT_BUFFER_SIZE", 2000)
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)

    asyncio.run(run())

    types = [item["type"] for item in actor._events]
    for expected in (
        "event.dealt",
        "event.bid_opened",
        "event.trump_declared",
        "event.bottom_buried",
        "event.bottom_revealed",
        "event.round_settled",
    ):
        assert expected in types
    actions = {entry["action"] for entry in actor.round_events}
    assert {"deal", "bid_open", "bury_bottom", "play", "round_settle"} <= actions


def test_bury_is_rejected_for_non_dealer(recorded) -> None:
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        # 先把亮主走完，进入扣底
        for _ in range(4):
            seat = actor.engine.currentTurn()
            options = actor.engine.legal_actions(seat)["actions"]
            pick = next((item for item in options if item["cards"]), options[-1])
            await actor.handle(
                f"u{seat}",
                {"type": "game.action", "data": {"action": pick["action"], "cards": pick["cards"]}},
            )
        assert actor.engine.phase == "BOTTOM"
        dealer = actor.engine.round.dealer_seat
        other = (dealer + 1) % 4
        hand = actor.engine.round.hands[dealer]
        await actor.handle(
            f"u{other}",
            {
                "type": "game.action",
                "data": {"action": "bury_bottom", "cards": [card.id for card in hand[:8]]},
            },
        )
        assert actor.connMessages[f"u{other}"].lastCode() == "NOT_YOUR_TURN"

    asyncio.run(run())


def test_next_round_after_settle(recorded) -> None:
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)
        assert actor.status == "settled"
        dealer = actor.engine.session.dealer_seat
        await actor.handle("u0", {"type": "game.next", "data": {}})
        assert actor.status == "playing"
        assert actor.engine.to_state()["round"]["round_no"] == 2
        assert actor.engine.round.dealer_seat == dealer

    asyncio.run(run())
    assert len(recorded["rounds"]) == 1


def test_pass_ace_finishes_match_and_closes_room(recorded) -> None:
    """打 A 且庄家方保庄 → 整场结束：写 FINISHED + 收桌（07 §1.10）。"""
    actor = _actor(level_start=14)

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
    finished = [item for item in actor._events if item["type"] == "event.game_finished"][0]
    assert [row["team_no"] for row in finished["data"]["scores"]] == [0, 1, 0, 1]
