"""掼蛋引擎：开局、出牌/过、接风、双下、结算与跨局（07 §3.2–§3.8）。"""

from __future__ import annotations

import pytest

from game.base import EngineError
from game.families.guandan.engine import PHASE_PLAY, PHASE_TRIBUTE
from tests.game.guandanFixture import autoPlayRound, cards, engineOf, prepare


def _play(engine, seat, *ids) -> list[dict]:
    return engine.apply(seat, {"action": "play", "cards": [card.id for card in cards(*ids)]})


def test_start_deals_two_decks_of_27() -> None:
    engine = engineOf(seed=7)
    events = engine.start()
    assert [len(hand) for hand in engine.round.hands] == [27, 27, 27, 27]
    assert sum(len(hand) for hand in engine.round.hands) == 108
    assert engine.round.level == 2
    assert engine.phase == PHASE_PLAY
    assert events[0]["type"] == "event.dealt"
    assert engine.session.ace_fail == [0, 0]

    snapshot = engine.public_state(0)
    assert len(snapshot["hand"]) == 27
    assert snapshot["level_no"] == 2
    assert snapshot["wild"]["suit"] == "H" and snapshot["wild"]["rank"] == 15
    assert [seat["team_no"] for seat in snapshot["seats"]] == [0, 1, 0, 1]
    assert engine.public_state(None)["hand"] == []


def test_pass_is_not_allowed_when_leading() -> None:
    engine = engineOf(seed=7)
    engine.start()
    seat = engine.currentTurn()
    with pytest.raises(EngineError) as error:
        engine.apply(seat, {"action": "pass"})
    assert error.value.code == "PASS_NOT_ALLOWED"


def test_follow_must_beat_lead() -> None:
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S3#0"),
            cards("S2#0", "S5#0"),
            cards("S6#0", "S7#0"),
            cards("S8#0", "S9#0"),
        ],
        turn=0,
        level=10,
    )
    _play(engine, 0, "S3#0")
    with pytest.raises(EngineError) as error:
        _play(engine, 1, "S2#0")
    assert error.value.code == "ILLEGAL_PLAY"
    _play(engine, 1, "S5#0")
    assert engine.currentTurn() == 2


def test_following_offers_pass_and_only_winning_options() -> None:
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S3#0"),
            cards("S2#0", "S5#0"),
            cards("S6#0", "S7#0"),
            cards("S8#0", "S9#0"),
        ],
        turn=0,
        level=10,
    )
    _play(engine, 0, "S3#0")
    actions = engine.legal_actions(1)["actions"]
    assert actions[-1]["action"] == "pass"
    plays = [item for item in actions if item["action"] == "play" and not item.get("open")]
    assert plays and all(item["kind"] in ("single", "bomb", "joker_bomb") for item in plays)


def test_follow_compares_against_current_highest_not_original_lead() -> None:
    """跟牌必须压「桌面当前最大的一手」，不是压本墩最初领出的那一手（07 §3.4）。"""
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S3#0", "S10#0"),
            cards("S4#0", "SJ#0"),
            cards("H4#0", "SQ#0"),
            cards("H5#0", "SK#0"),
        ],
        turn=0,
        level=10,
    )
    _play(engine, 0, "S3#0")
    _play(engine, 1, "S4#0")
    actions = engine.legal_actions(2)["actions"]
    plays = [item for item in actions if item["action"] == "play" and not item.get("open")]
    assert all("H4#0" not in (item["cards"] or []) for item in plays), "同点 4 不能压当前的 S4"
    assert any("SQ#0" in item["cards"] for item in plays)
    with pytest.raises(EngineError) as error:
        engine.apply(2, {"action": "play", "cards": ["H4#0"]})
    assert error.value.code == "ILLEGAL_PLAY"

    _play(engine, 2, "SQ#0")
    assert engine.currentTurn() == 3
    actions = engine.legal_actions(3)["actions"]
    plays = [item for item in actions if item["action"] == "play" and not item.get("open")]
    assert all("H5#0" not in (item["cards"] or []) for item in plays), "5 不能压当前的 Q"
    assert any("SK#0" in item["cards"] for item in plays)


def test_relay_partner_leads_after_running_out() -> None:
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S3#0"),
            cards("S4#0", "S5#0"),
            cards("S6#0", "S7#0"),
            cards("S8#0", "S9#0"),
        ],
        turn=0,
        level=10,
    )
    events = _play(engine, 0, "S3#0")
    assert any(event["type"] == "event.played" for event in events)
    assert engine.round.ranks == [0]
    for seat in (1, 2, 3):
        engine.apply(seat, {"action": "pass"})
    assert engine.currentTurn() == 2  # 接风：对家领出
    assert engine.round.lead_seat == 2
    assert engine.round.relay_seat == 2
    assert engine.public_state(0)["trick"]["relay_seat"] == 2
    # 接风位真正打出下一手后，接风提示清除
    _play(engine, 2, "S6#0")
    assert engine.round.relay_seat is None
    assert engine.public_state(0)["trick"]["relay_seat"] is None


def test_double_down_ends_round_as_soon_as_partners_finish() -> None:
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S3#0"),
            cards("S5#0", "S6#0"),
            cards("S4#0"),
            cards("S7#0", "S8#0"),
        ],
        turn=0,
        level=10,
    )
    _play(engine, 0, "S3#0")
    engine.apply(1, {"action": "pass"})
    events = _play(engine, 2, "S4#0")
    settlement = engine.settlement()
    assert settlement is not None
    assert settlement["detail"]["ranks"][:2] == [0, 2]
    assert settlement["detail"]["promote"] == 3
    assert settlement["score_delta"] == [3, 0, 3, 0]
    assert any(event["type"] == "event.round_settled" for event in events)
    assert any(event["type"] == "event.ace_result" for event in events)


def test_report_count_after_playing() -> None:
    engine = engineOf(seed=7)
    engine.start()
    eleven = [f"S{rank}#0" for rank in (3, 4, 5, 6, 7, 8, 9)] + ["SJ#0", "SQ#0", "SK#0", "SA#0"]
    prepare(
        engine,
        [
            cards(*eleven),
            cards("S3#0", "S4#0"),
            cards("S5#0", "S6#0"),
            cards("S7#0", "S8#0"),
        ],
        turn=0,
        level=10,
    )
    events = _play(engine, 0, "S3#0")
    played = next(event for event in events if event["type"] == "event.played")
    assert played["data"]["hand_count"] == 10
    assert played["data"]["report_count"] == 10


def test_auto_round_settles_and_records_levels() -> None:
    engine = engineOf(seed=20261213)
    engine.start()
    autoPlayRound(engine)
    settlement = engine.settlement()
    assert settlement is not None
    assert settlement["score_unit"] == "level"
    assert settlement["match_over"] is False
    detail = settlement["detail"]
    assert sorted(detail["ranks"]) == [0, 1, 2, 3]
    head = detail["head_seat"]
    assert detail["ranks"][0] == head
    assert engine.session.levels[head % 2] == 2 + detail["promote"]
    assert engine.phase == "SETTLE"


def test_second_round_runs_tribute_and_keeps_hand_counts() -> None:
    engine = engineOf(seed=20261213)
    engine.start()
    autoPlayRound(engine)
    engine.nextRound()
    assert engine.round.round_no == 2
    assert [len(hand) for hand in engine.round.hands] == [27, 27, 27, 27]
    plan = engine.round.tribute
    assert plan is not None and plan.mode in ("single", "double", "none")
    if plan.pairs and not plan.resisted:
        assert engine.phase == PHASE_TRIBUTE
        seat = engine.currentTurn()
        actions = engine.legal_actions(seat)["actions"]
        assert actions and actions[0]["action"] == "tribute"
        # 进贡牌必须与规则算出的那张一致
        forced = actions[0]["cards"][0]
        others = [card.id for card in engine.round.hands[seat] if card.id != forced]
        if others:
            with pytest.raises(EngineError):
                engine.apply(seat, {"action": "tribute", "cards": [others[0]]})
        engine.apply(seat, {"action": "tribute", "cards": [forced]})
    autoPlayRound(engine)
    settlement = engine.settlement()
    assert settlement is not None
    if plan.pairs:
        assert len(engine.round.tributed) == len(plan.pairs)
        for record in engine.round.returned:
            assert record["from_seat"] in {item["to_seat"] for item in plan.pairs}


def test_tribute_returns_only_small_cards() -> None:
    engine = engineOf(seed=20261213)
    engine.start()
    autoPlayRound(engine)
    engine.nextRound()
    plan = engine.round.tribute
    if not plan.pairs or plan.resisted:
        pytest.skip("这局没有进贡环节")
    # 走完进贡，进入还贡
    steps = 0
    while engine.phase == PHASE_TRIBUTE and steps < 8:
        seat = engine.currentTurn()
        actions = engine.legal_actions(seat)["actions"]
        assert actions, "还贡阶段必须有可选牌或自动免还"
        action = actions[0]
        if action["action"] == "return_tribute":
            chosen = action["cards"][0]
            card = next(card for card in engine.round.hands[seat] if card.id == chosen)
            assert int(card.rank) <= 10
        engine.apply(seat, {"action": action["action"], "cards": action.get("cards") or []})
        steps += 1
    assert engine.phase == PHASE_PLAY
    assert [len(hand) for hand in engine.round.hands] == [27, 27, 27, 27]


def test_round_one_has_no_tribute() -> None:
    engine = engineOf(seed=99)
    engine.start()
    assert engine.round.tribute is not None
    assert engine.round.tribute.mode == "none"
    assert engine.phase == PHASE_PLAY


def test_public_state_carries_wild_and_tribute_views() -> None:
    """前端契约（05 §4.5.2）：快照必须带 `wild` / `tribute` 与 `seats[].rank/report`。"""
    engine = engineOf(seed=20261213)
    engine.start()
    snapshot = engine.public_state(0)
    assert snapshot["wild"] == {
        "suit": "H",
        "rank": 15,
        "label": "♥2",
        "desc": "逢人配（红桃级牌）",
    }
    assert [seat["team_no"] for seat in snapshot["seats"]] == [0, 1, 0, 1]
    assert all(seat["rank"] == 0 and seat["report"] is False for seat in snapshot["seats"])

    autoPlayRound(engine)
    engine.nextRound()
    plan = engine.round.tribute
    if not plan.pairs or plan.resisted:
        pytest.skip("这局没有进贡环节")

    view = engine.public_state(0)["tribute"]
    assert view["mode"] in ("single", "double")
    assert view["stage"] == "tribute" and view["open"] is True
    assert view["first_lead"] == engine.round.first_lead
    assert len(view["pairs"]) == len(plan.pairs)
    payer = engine.currentTurn()
    action = engine.legal_actions(payer)["actions"][0]
    assert action["action"] == "tribute" and action["label"].startswith("进贡 ")
    ## 改正 #6：label 里的牌名是中文（如「进贡 黑桃A」），不是裸键
    assert action["label"].split(" ", 1)[1][0] in "黑红梅方"

    engine.apply(payer, {"action": "tribute", "cards": action["cards"]})
    view = engine.public_state(0)["tribute"]
    assert view["tributed"][0]["card"] == action["cards"][0]
    if len(plan.pairs) == 1:
        assert view["stage"] == "return" and view["open"] is True
        target = view["pairs"][0]["to_seat"]
        options = engine.legal_actions(target)["actions"]
        assert options and options[0]["action"] == "return_tribute"
        engine.apply(target, {"action": "return_tribute", "cards": options[0]["cards"]})
        done = engine.public_state(0)["tribute"]
        assert done["open"] is False
        assert done["returned"][0]["card"] == options[0]["cards"][0]


def test_wild_declared_in_played_event() -> None:
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S2#0", "S3#0", "S4#0", "H10#0", "S6#0"),
            cards("S3#0", "S4#0"),
            cards("S5#0", "S6#0"),
            cards("S7#0", "S8#0"),
        ],
        turn=0,
        level=10,
    )
    events = _play(engine, 0, "S2#0", "S3#0", "S4#0", "H10#0", "S6#0")
    played = next(event for event in events if event["type"] == "event.played")
    declared = played["data"]["declared_wild"]
    assert len(declared) == 1
    assert declared[0]["card"] == "H10#0"
    assert declared[0]["as_rank"] == 5
    assert played["data"]["declared_text"] == "红桃10 作 黑桃5"


def test_open_play_allows_unlisted_triple_and_keeps_hint_cards() -> None:
    """四张 6 只能从枚举里取到一组三张；任取另三张也要能提交（线上「3 个 6」反馈）。"""
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S5#0", "H5#0", "C5#0", "D3#0"),
            cards("S6#0", "H6#0", "C6#0", "D6#0", "S8#0"),
            cards("S3#0", "S4#0"),
            cards("S7#0", "S8#1"),
        ],
        turn=0,
        level=10,
    )
    _play(engine, 0, "S5#0", "H5#0", "C5#0")
    actions = engine.legal_actions(1)["actions"]
    openActions = [
        item for item in actions if item["action"] == "play" and item.get("open") is True
    ]
    assert len(openActions) == 1
    assert openActions[0]["cards"] == [] and "count" not in openActions[0]
    assert actions[-1]["action"] == "pass"

    concrete = [
        item for item in actions if item["action"] == "play" and not item.get("open")
    ]
    triples = [set(item["cards"]) for item in concrete if item.get("kind") == "triple"]
    chosen = {"H6#0", "C6#0", "D6#0"}
    assert triples and chosen not in triples, "枚举只给出一组三张 6，另三张应走 open"

    engine.apply(1, {"action": "play", "cards": ["D6#0", "H6#0", "C6#0"]})
    assert engine.currentTurn() == 2
    assert engine.round.last_play["pattern"].kind == "triple"
    assert engine.round.last_play["pattern"].natural_rank == 6
    assert set(card.id for card in engine.round.last_play["cards"]) == chosen


def test_open_play_not_offered_when_no_play_can_beat_lead() -> None:
    """跟牌压不住时只有「过」；不能凭 open 动作假装还有牌可出。"""
    engine = engineOf(seed=7)
    engine.start()
    prepare(
        engine,
        [
            cards("S5#0", "H5#0", "C5#0", "D3#0"),
            cards("S3#0", "H4#0", "C7#0"),
            cards("S6#0", "S7#0"),
            cards("S8#0", "S9#0"),
        ],
        turn=0,
        level=10,
    )
    _play(engine, 0, "S5#0", "H5#0", "C5#0")
    actions = engine.legal_actions(1)["actions"]
    assert [item["action"] for item in actions] == ["pass"]
