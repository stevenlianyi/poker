"""拱猪接入 RoomActor 的端到端用例（04 §9.3–§9.6；S8 验收「一局可经 WS 完整打完并落库」）。

不连数据库：把 `realtime/persist.py` 的写入函数替换成记录器，验证
`game.start → game.action … → event.round_settled → pk_game_round/pk_game_player`
这条链路的调用与数据形状。
"""

from __future__ import annotations

import asyncio

import pytest

from realtime import persist
from realtime.room import RoomActor
from realtime.snapshot import buildSnapshot
from tests.game.gongzhuFixture import snapshotOf


class FakeConn:
    """最小 WebSocket 替身：只记录服务端下发的信封。"""

    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.messages.append(message)

    def types(self) -> list[str]:
        return [item.get("type") for item in self.messages]

    def lastCode(self) -> str:
        for item in reversed(self.messages):
            if item.get("type") == "error":
                return str((item.get("data") or {}).get("code") or "")
        return ""


def _actor(**overrides) -> RoomActor:
    actor = RoomActor(
        room_id=41,
        room_code="428915",
        room_name="拱猪测试",
        host_login_id="u0",
        group_id=7,
        group_code="lianjia",
        group_name="周末牌局",
        rule_family_code="gongzhu",
        rule_family_name="拱猪",
        template_id=1,
        template_name="拱猪·一副 1000 分",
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
    """把落库替换成记录器（同步函数，走 run_in_threadpool 也安全）。"""
    calls = {"rounds": [], "players": [], "finished": [], "closed": [], "started": []}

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

    monkeypatch.setattr(persist, "start_game", _start)
    monkeypatch.setattr(persist, "mark_room_playing", lambda *a, **k: 1)
    monkeypatch.setattr(persist, "save_round", _save_round)
    monkeypatch.setattr(persist, "save_player_totals", _save_players)
    monkeypatch.setattr(persist, "update_game_state", lambda *a, **k: 1)
    monkeypatch.setattr(persist, "finish_game", _finish)
    monkeypatch.setattr(persist, "close_room", _close)
    return calls


async def _playOneRound(actor: RoomActor, maxSteps: int = 400) -> None:
    """自动打完当前局（每一步都经 `game.action` 入口）。"""
    while actor.status == "playing":
        seat = actor.engine.currentTurn()
        actions = [
            item for item in actor.engine.legal_actions(seat)["actions"] if item["action"] == "play"
        ]
        assert actions, f"座位 {seat} 没有合法出牌"
        await actor.handle(
            f"u{seat}",
            {"type": "game.action", "data": {"action": "play", "cards": actions[0]["cards"]}},
        )
        maxSteps -= 1
        assert maxSteps > 0, "一局不应该超过 4×26 步"


def test_room_start_plays_round_and_persists(recorded) -> None:
    """一局打完：写 pk_game_round（含事件日志）+ pk_game_player 累计。"""
    actor = _actor(round_limit=0, target_score=1000)

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        assert actor.status == "playing"
        assert actor.game_id == 100
        await _playOneRound(actor)

    asyncio.run(run())

    assert len(recorded["started"]) == 1
    assert actor.status == "settled"
    assert len(recorded["rounds"]) == 1
    args, _kwargs = recorded["rounds"][0]
    gameID, groupID, settlement, events = args
    assert (gameID, groupID) == (100, 7)
    assert settlement["round_no"] == 1
    assert len(settlement["score_delta"]) == 4
    assert events, "eventsJson 不能为空"
    for entry in events:
        assert set(entry) == {"seq", "seat", "action", "cards", "ts"}
    assert [entry["seq"] for entry in events] == sorted(entry["seq"] for entry in events)

    assert len(recorded["players"]) == 1
    players = recorded["players"][0][0][2]
    assert [row["seat"] for row in players] == [0, 1, 2, 3]
    assert sum(row["total_score"] for row in players) == sum(settlement["score_delta"])
    assert [row["final_rank"] for row in players] == [1, 2, 3, 4] or sorted(
        row["final_rank"] for row in players
    ) == [1, 2, 3, 4]


def test_round_limit_ends_match_and_closes_room(recorded) -> None:
    """`roundLimit=1` 打完即 `MATCH_END`：写 FINISHED + 收桌。"""
    actor = _actor(round_limit=1, target_score=1000)

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)

    asyncio.run(run())

    assert actor.closed is True
    assert actor.status == "closed"
    assert len(recorded["finished"]) == 1
    assert len(recorded["closed"]) == 1
    types = [item["type"] for item in actor._events]
    assert "event.game_finished" in types
    assert "event.room_closed" in types


def test_target_score_hit_closes_room(recorded) -> None:
    """`targetScore` 命中即收桌（07 §2.11）。这里把目标压到 1 分，首局必然命中。"""
    actor = _actor(target_score=1, round_limit=0)

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)

    asyncio.run(run())

    assert actor.closed is True
    assert actor.engine.settlement()["match_end_reason"] == "target_score"
    finished = [
        item for item in actor._events if item["type"] == "event.game_finished"
    ]
    assert finished and finished[0]["data"]["reason"] == "target_score"
    assert len(recorded["finished"]) == 1
    assert len(recorded["closed"]) == 1


def test_next_round_after_settle(recorded) -> None:
    """`game.next`：结算后开下一局，局号与种子递增。"""
    actor = _actor(round_limit=0, target_score=1000)

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await _playOneRound(actor)
        assert actor.status == "settled"
        await actor.handle("u0", {"type": "game.next", "data": {}})
        assert actor.status == "playing"
        assert actor.engine.to_state()["round"]["round_no"] == 2

    asyncio.run(run())
    assert len(recorded["rounds"]) == 1


def test_game_next_requires_host_and_settled(recorded) -> None:
    actor = _actor()

    async def run() -> None:
        await actor.handle("u1", {"type": "game.start", "data": {}})
        assert actor.connMessages["u1"].lastCode() == "NOT_HOST"
        await actor.handle("u0", {"type": "game.start", "data": {}})
        await actor.handle("u0", {"type": "game.next", "data": {}})
        assert actor.connMessages["u0"].lastCode() == "NOT_SETTLED"

    asyncio.run(run())


def test_start_requires_full_table(recorded) -> None:
    actor = _actor()
    actor.slots[3] = None

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})
        assert actor.connMessages["u0"].lastCode() == "NOT_ENOUGH"
        assert actor.engine is None
        assert recorded["started"] == []

    asyncio.run(run())


def test_snapshot_after_start_hides_other_hands(recorded) -> None:
    """开局后快照：本人 26 张、他人只有 hand_count，且 `legal` 只给当前座位。"""
    actor = _actor()

    async def run() -> None:
        await actor.handle("u0", {"type": "game.start", "data": {}})

    asyncio.run(run())

    snapshot = buildSnapshot(actor, 0, "u0")
    assert snapshot["round_no"] == 1
    assert snapshot["phase"] == "reveal"
    assert len(snapshot["hand"]) == 26
    assert [seat["hand_count"] for seat in snapshot["seats"]] == [26, 26, 26, 26]
    assert snapshot["game"]["game_id"] == 100

    # 轮到谁，谁才有出牌候选（亮牌阶段另外可能还有 reveal 候选）
    turn = snapshot["turn"]
    turnSnapshot = buildSnapshot(actor, turn, f"u{turn}")
    assert any(item["action"] == "play" for item in turnSnapshot["legal"]["actions"])

    other = buildSnapshot(actor, 1, "u1")
    assert len(other["hand"]) == 26
    assert other["hand"] != snapshot["hand"]

    spectator = buildSnapshot(actor, None, "viewer")
    assert spectator["hand"] == []
    assert spectator["legal"] == {"actions": []}
