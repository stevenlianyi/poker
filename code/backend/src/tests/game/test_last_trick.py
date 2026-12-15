"""最近一墩 `last_trick`（04 §9.6、05 §4.5.5，U3）。

覆盖三族：初始 `last_trick` 为 null；结算一墩后快照 `last_trick` 正确且与
`event.trick_settled` 一致；新一墩进行中 `last_trick` 保持不变。掼蛋另断言
`passed` 为排序后的过牌座位，快照 `schemaVersion` = 6（U7 新增 `bid` 后）。
"""

from __future__ import annotations

from realtime.room import RoomActor
from realtime.snapshot import SNAPSHOT_SCHEMA_VERSION, buildSnapshot
from tests.game.gongzhuFixture import engineOf as gongzhuEngine
from tests.game.gongzhuFixture import snapshotOf as gongzhuSnapshotOf
from tests.game.guandanFixture import engineOf as guandanEngine
from tests.game.guandanFixture import snapshotOf as guandanSnapshotOf
from tests.game.shuangkouFixture import engineOf as shuangkouEngine
from tests.game.shuangkouFixture import snapshotOf as shuangkouSnapshotOf


def _actor(family: str, snapshot: dict, engine) -> RoomActor:
    actor = RoomActor(
        room_id=51,
        room_code="628915",
        room_name="最近一墩测试",
        host_login_id="u0",
        group_id=8,
        group_code="lianjia",
        group_name="周末牌局",
        rule_family_code=family,
        rule_family_name=family,
        rule_snapshot=snapshot,
    )
    for seat in range(4):
        loginID = f"u{seat}"
        actor.remember(loginID, f"玩家{seat}")
        actor.takeSeat(loginID, seat)
    actor.engine = engine
    actor.status = "playing"
    actor.game_id = 1
    return actor


def _playFirst(engine, seat: int) -> list[dict]:
    actions = [
        item for item in engine.legal_actions(seat)["actions"] if item["action"] == "play"
    ]
    assert actions, f"座位 {seat} 没有合法出牌"
    return engine.apply(seat, {"action": "play", "cards": actions[0]["cards"]})


def _advanceShuangkouToPlay(engine) -> None:
    from game.families.shuangkou.engine import PHASE_BID, PHASE_BOTTOM

    guard = 0
    while engine.phase != "PLAY":
        guard += 1
        assert guard < 100
        if engine.phase == PHASE_BID:
            seat = engine.round.bidding.pendingSeats()[0]
            options = engine.legal_actions(seat)["actions"]
            pick = next((item for item in options if item.get("cards")), options[-1])
            engine.apply(seat, {"action": pick["action"], "cards": pick.get("cards") or []})
        elif engine.phase == PHASE_BOTTOM:
            seat = engine.currentTurn()
            size = engine.round.bottom_size
            hand = sorted(engine.round.hands[seat], key=lambda card: (card.rank, card.id))
            engine.apply(
                seat,
                {"action": "bury_bottom", "cards": [card.id for card in hand[:size]]},
            )


def _settleEvent(events: list[dict]) -> dict:
    return next(item for item in events if item["type"] == "event.trick_settled")


def _assertLastTrick(actor, engine, settled: dict) -> dict:
    snapshot = buildSnapshot(actor, 0, "u0")
    assert snapshot["schemaVersion"] == SNAPSHOT_SCHEMA_VERSION == 6
    last = snapshot["last_trick"]
    assert last is not None
    data = settled["data"]
    assert last["trick_no"] == data["trick_no"]
    assert last["lead_seat"] == data["lead_seat"]
    assert last["winner_seat"] == data["winner_seat"]
    assert last["winner_team_no"] == data["winner_team_no"]
    assert last["points"] == data["points"]
    assert last["plays"] == [
        {"seat": int(item["seat"]), "cards": [str(card) for card in item["cards"]]}
        for item in data["cards"]
    ]
    # 当前墩已清空，最近一墩保留
    assert snapshot["trick"]["plays"] == []
    # 引擎公开视图与快照一致
    assert engine.public_state(0)["last_trick"] == last
    return snapshot


def _assertNewTrickKeepsLast(actor, engine) -> None:
    before = buildSnapshot(actor, 0, "u0")["last_trick"]
    seat = engine.currentTurn()
    _playFirst(engine, seat)
    after = buildSnapshot(actor, 0, "u0")
    assert after["last_trick"] == before
    assert len(after["trick"]["plays"]) == 1


def test_shuangkou_last_trick() -> None:
    engine = shuangkouEngine(seed=42)
    engine.start()
    actor = _actor("shuangkou", shuangkouSnapshotOf(), engine)

    initial = buildSnapshot(actor, 0, "u0")
    assert initial["last_trick"] is None
    assert initial["schemaVersion"] == 6

    _advanceShuangkouToPlay(engine)
    events: list[dict] = []
    for _ in range(4):
        events += _playFirst(engine, engine.currentTurn())
    settled = _settleEvent(events)
    snapshot = _assertLastTrick(actor, engine, settled)
    assert snapshot["last_trick"]["passed"] == []
    _assertNewTrickKeepsLast(actor, engine)


def test_gongzhu_last_trick() -> None:
    engine = gongzhuEngine(seed=2026)
    engine.start()
    actor = _actor("gongzhu", gongzhuSnapshotOf(), engine)

    initial = buildSnapshot(actor, 0, "u0")
    assert initial["last_trick"] is None

    events: list[dict] = []
    for _ in range(4):
        events += _playFirst(engine, engine.currentTurn())
    settled = _settleEvent(events)
    snapshot = _assertLastTrick(actor, engine, settled)
    assert snapshot["last_trick"]["winner_team_no"] == 0
    assert snapshot["last_trick"]["passed"] == []
    _assertNewTrickKeepsLast(actor, engine)


def test_guandan_last_trick_keeps_passed_seats() -> None:
    engine = guandanEngine(seed=20261213)
    engine.start()
    actor = _actor("guandan", guandanSnapshotOf(), engine)

    initial = buildSnapshot(actor, 0, "u0")
    assert initial["last_trick"] is None

    events = _playFirst(engine, engine.currentTurn())
    passed: list[int] = []
    for _ in range(3):
        seat = engine.currentTurn()
        actions = engine.legal_actions(seat)["actions"]
        assert any(item["action"] == "pass" for item in actions)
        events += engine.apply(seat, {"action": "pass"})
        passed.append(seat)
    settled = _settleEvent(events)
    snapshot = _assertLastTrick(actor, engine, settled)
    assert snapshot["last_trick"]["passed"] == sorted(passed)
    assert snapshot["last_trick"]["winner_team_no"] == settled["data"]["winner_team_no"]
    # 结算后当前墩 passed 清空；最近一墩保留排序后的过牌座位
    assert snapshot["trick"]["passed"] == []
    assert snapshot["last_trick"]["passed"] == sorted(passed)
    _assertNewTrickKeepsLast(actor, engine)
