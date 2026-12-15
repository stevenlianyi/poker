"""升级(双扣) 引擎整局流程与四家同时竞拍（07 §1、§5.1；04 §9.5/§9.6，U7）。

覆盖：发牌 → 四家同时亮主竞拍（每家一次、实时广播、窗口关闭单次定主）→ 扣底 →
出牌 → 结算的事件链、快照隐私与 `bid` 段、首局/后续局庄家、权重/时间戳、
超时自动不亮主、同 seed 重放一致、连打多局与过 A 收场。
"""

from __future__ import annotations

import pytest

from game.base import PHASE_MATCH_END, PHASE_SETTLE, EngineError
from game.families.shuangkou.engine import PHASE_BID, PHASE_BOTTOM, PHASE_PLAY, ShuangkouEngine
from tests.game.shuangkouFixture import autoPlayRound, cards, engineOf, paramsOf


def _types(events) -> list[str]:
    return [event["type"] for event in events]


def _setHands(engine, hands: dict[int, list]) -> None:
    """测试用：直接设定亮主阶段各座位手牌（不改变发牌/session 状态）。"""
    for seat in range(4):
        engine.round.hands[seat] = list(hands.get(seat) or [])


def test_round_walks_all_phases():
    engine = engineOf(seed=42)
    events = engine.start()
    assert engine.phase == PHASE_BID
    assert _types(events)[:3] == ["event.dealt", "event.bid_opened", "event.phase_changed"]
    assert events[0]["data"]["hand_count"] == 25
    assert events[0]["data"]["bottom_count"] == 8

    played = autoPlayRound(engine)
    assert engine.phase == PHASE_SETTLE
    types = _types(played)
    assert "event.bid_submitted" in types
    assert "event.trump_declared" in types
    assert "event.bottom_buried" in types
    assert "event.played" in types
    assert "event.trick_settled" in types
    assert "event.bottom_revealed" in types
    assert "event.round_settled" in types
    assert "event.dealer_changed" in types
    assert types[-1] == "event.dealer_changed"


def test_play_count_matches_hand_size():
    """2 副 4 人：每人 25 张，全局正好 100 手出牌（25 轮 × 4 家）。"""
    engine = engineOf(seed=7)
    engine.start()
    events = autoPlayRound(engine)
    plays = [event for event in events if event["type"] == "event.played"]
    tricks = [event for event in events if event["type"] == "event.trick_settled"]
    assert len(plays) == 100
    assert len(tricks) == 25


def test_settlement_detail_is_consistent():
    engine = engineOf(seed=42)
    engine.start()
    autoPlayRound(engine)
    settlement = engine.settlement()
    detail = settlement["detail"]
    assert settlement["score_unit"] == "level"
    assert len(settlement["score_delta"]) == 4
    # 两队各 2 席：胜方两席各升 promote 级
    assert sum(settlement["score_delta"]) == detail["promote"] * 2
    assert detail["total"] == detail["defender_points"] + detail["squeeze"]["score"]
    assert detail["bottom"]["count"] == 8
    assert detail["threshold"] == 80
    assert detail["next_dealer_seat"] == (
        (detail["dealer_seat"] + 2) % 4 if detail["side"] == "dealer" else (detail["dealer_seat"] + 1) % 4
    )


def test_public_state_hides_other_hands_and_bottom():
    engine = engineOf(seed=42)
    engine.start()
    view = engine.public_state(0)
    assert len(view["hand"]) == 25
    assert all(cardID.endswith("#0") or cardID.endswith("#1") for cardID in view["hand"])
    assert view["bottom"]["buried"] is False
    assert "cards" not in view["bottom"]
    assert view["phase"] == "bid"
    # 观战者拿不到任何手牌明文
    spectator = engine.public_state(None)
    assert spectator["hand"] == []
    assert spectator["legal"]["actions"] == []


def test_public_state_exposes_trump_after_bid():
    engine = engineOf(seed=42)
    engine.start()
    autoPlayRound(engine)
    view = engine.public_state(0)
    assert view["trump_mode"] in ("suit", "noTrump")
    if view["trump_mode"] == "noTrump":
        assert view["trump_suit"] is None
    else:
        assert view["trump_suit"] in ("S", "H", "C", "D")
    assert view["trump"]["level_label"] == "2"
    assert view["trump"]["trump_count"] in (36, 4)
    assert view["score"]["level_no"] == 2
    assert view["bottom"]["score"] is not None  # 结算后才公开底分
    assert view["bid"] is None


def test_start_opens_simultaneous_bid_without_turn_or_polling():
    engine = engineOf(seed=42)
    events = engine.start()
    assert _types(events) == ["event.dealt", "event.bid_opened", "event.phase_changed"]
    assert "event.turn_changed" not in _types(events)

    opened = events[1]["data"]
    assert opened["seats"] == [0, 1, 2, 3]
    assert "turn_seat" not in opened
    assert opened["deadline"] is None
    phase = events[2]["data"]
    assert phase == {"phase": "bid", "turn_seat": None, "deadline": None}

    assert engine.currentTurn() is None
    view = engine.public_state(0)
    assert view["turn"] is None
    assert view["bid"] == {
        "open": True,
        "seats": [0, 1, 2, 3],
        "submitted": [],
        "pending": [0, 1, 2, 3],
        "bids": [],
        "deadline": None,
    }
    for seat in range(4):
        options = engine.legal_actions(seat)["actions"]
        assert options
        assert options[-1] == {"action": "reveal_trump", "cards": [], "label": "不亮主"}


def test_bid_submitted_broadcast_realtime_and_close_once():
    engine = engineOf(seed=42)
    engine.start()
    for seat in range(4):
        options = engine.legal_actions(seat)["actions"]
        pick = next((item for item in options if item["cards"]), options[-1])
        events = engine.apply(
            seat,
            {"action": pick["action"], "cards": pick["cards"]},
            receivedAt=1000.0 + seat,
        )
        submitted = [event for event in events if event["type"] == "event.bid_submitted"]
        assert len(submitted) == 1
        data = submitted[0]["data"]
        assert {
            "seat", "action", "mode", "cards", "suit", "count",
            "no_trump", "label", "submitted_seats", "pending_seats",
        } <= set(data)
        assert data["seat"] == seat
        assert data["submitted_seats"] == list(range(seat + 1))
        assert data["pending_seats"] == list(range(seat + 1, 4))

        if seat < 3:
            assert engine.phase == PHASE_BID
            assert not any(event["type"] == "event.trump_declared" for event in events)
            assert not any(event["type"] == "event.turn_changed" for event in events)
            view = engine.public_state(0)
            assert view["turn"] is None
            assert view["bid"]["submitted"] == list(range(seat + 1))
            assert view["bid"]["pending"] == list(range(seat + 1, 4))
            assert len(view["bid"]["bids"]) == seat + 1
            assert engine.legal_actions(seat)["actions"] == []
        else:
            assert engine.phase == PHASE_BOTTOM
            declared = [event for event in events if event["type"] == "event.trump_declared"]
            assert len(declared) == 1
            assert declared[0]["data"]["mode"] in ("reveal", "counter", "flip")
            assert any(event["type"] == "event.dealer_changed" for event in events)
            assert any(event["type"] == "event.phase_changed" for event in events)
            assert engine.public_state(0)["bid"] is None
            assert engine.currentTurn() == engine.round.dealer_seat


def test_each_seat_submits_once_and_no_actions_afterwards():
    engine = engineOf(seed=4)
    engine.start()
    events = engine.apply(0, {"action": "reveal_trump", "cards": []}, receivedAt=1.0)
    assert _types(events) == ["event.bid_submitted"]
    assert events[0]["data"]["mode"] == "skip"
    assert engine.phase == PHASE_BID
    assert engine.legal_actions(0)["actions"] == []
    with pytest.raises(EngineError) as error:
        engine.apply(0, {"action": "reveal_trump", "cards": []}, receivedAt=2.0)
    assert error.value.code == "BAD_ACTION"
    # 其余未提交座位仍可提交（无轮询，不依赖 currentTurn）
    assert engine.currentTurn() is None
    assert engine.legal_actions(1)["actions"]


def test_allow_counter_false_only_first_valid_reveal_takes_effect():
    engine = engineOf(seed=42, level_start=7, allow_counter=False)
    engine.start()
    _setHands(engine, {0: cards("S7#0", "S7#1"), 1: cards("JOKER_BIG#0")})
    engine.apply(
        0,
        {"action": "reveal_trump", "cards": ["S7#0", "S7#1"]},
        receivedAt=1.0,
    )
    assert engine.legal_actions(1)["actions"] == [
        {"action": "reveal_trump", "cards": [], "label": "不亮主"}
    ]
    with pytest.raises(EngineError) as error:
        engine.apply(1, {"action": "reveal_trump", "cards": ["JOKER_BIG#0"]}, receivedAt=2.0)
    assert error.value.code == "BAD_TRUMP"
    events: list[dict] = []
    events.extend(engine.apply(1, {"action": "reveal_trump", "cards": []}, receivedAt=2.0))
    events.extend(engine.apply(2, {"action": "reveal_trump", "cards": []}, receivedAt=3.0))
    events.extend(engine.apply(3, {"action": "reveal_trump", "cards": []}, receivedAt=4.0))
    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert len(declared) == 1
    assert declared[0]["data"]["seat"] == 0
    assert declared[0]["data"]["mode"] == "reveal"
    assert declared[0]["data"]["suit"] == "S"


def test_skip_without_revealable_cards_is_available():
    engine = engineOf(seed=20)
    engine.start()
    _setHands(engine, {0: []})
    options = engine.legal_actions(0)["actions"]
    assert options == [{"action": "reveal_trump", "cards": [], "label": "不亮主"}]
    events = engine.apply(0, {"action": "reveal_trump", "cards": []})
    assert _types(events) == ["event.bid_submitted"]


def test_first_round_winner_sits_dealer_and_weight_beats_submit_order():
    engine = engineOf(seed=42, level_start=7)
    engine.start()
    baseDealer = engine.round.base_dealer
    winnerSeat = (baseDealer + 1) % 4
    otherSeat = (baseDealer + 2) % 4
    _setHands(
        engine,
        {
            winnerSeat: cards("JOKER_BIG#0", "JOKER_BIG#1"),
            otherSeat: cards("S7#0", "S7#1"),
        },
    )
    engine.apply(
        winnerSeat,
        {"action": "reveal_trump", "cards": ["JOKER_BIG#0", "JOKER_BIG#1"]},
        receivedAt=2.0,
    )
    engine.apply(
        otherSeat,
        {"action": "reveal_trump", "cards": ["S7#0", "S7#1"]},
        receivedAt=1.0,
    )
    events: list[dict] = []
    for seat in range(4):
        if seat in (winnerSeat, otherSeat):
            continue
        events.extend(
            engine.apply(seat, {"action": "reveal_trump", "cards": []}, receivedAt=3.0)
        )
    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert len(declared) == 1
    assert declared[0]["data"]["seat"] == winnerSeat
    assert declared[0]["data"]["no_trump"] is True
    assert declared[0]["data"]["mode"] == "reveal"
    assert engine.phase == PHASE_BOTTOM
    # 仅首局：亮主胜者坐庄（即使不属于基础庄家队伍）
    assert engine.round.dealer_seat == winnerSeat
    assert engine.session.dealer_seat == winnerSeat
    dealerEvent = next(event for event in events if event["type"] == "event.dealer_changed")
    assert dealerEvent["data"]["dealer_seat"] == winnerSeat


def test_equal_weight_earlier_server_time_wins_in_engine():
    engine = engineOf(seed=42, level_start=7)
    engine.start()
    baseDealer = engine.round.base_dealer
    _setHands(engine, {0: cards("D7#0"), 1: cards("S7#0")})
    engine.apply(0, {"action": "reveal_trump", "cards": ["D7#0"]}, receivedAt=200.0)
    engine.apply(1, {"action": "reveal_trump", "cards": ["S7#0"]}, receivedAt=100.0)
    events: list[dict] = []
    events.extend(engine.apply(2, {"action": "reveal_trump", "cards": []}, receivedAt=300.0))
    events.extend(engine.apply(3, {"action": "reveal_trump", "cards": []}, receivedAt=300.0))
    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert len(declared) == 1
    assert declared[0]["data"]["seat"] == 1
    assert declared[0]["data"]["suit"] == "S"
    assert declared[0]["data"]["mode"] == "counter"
    assert engine.round.dealer_seat == 1
    assert baseDealer in range(4)


def test_equal_weight_equal_time_uses_receive_order():
    engine = engineOf(seed=42, level_start=7)
    engine.start()
    _setHands(engine, {0: cards("D7#0"), 1: cards("S7#0")})
    engine.apply(0, {"action": "reveal_trump", "cards": ["D7#0"]}, receivedAt=100.0)
    engine.apply(1, {"action": "reveal_trump", "cards": ["S7#0"]}, receivedAt=100.0)
    events: list[dict] = []
    events.extend(engine.apply(2, {"action": "reveal_trump", "cards": []}, receivedAt=100.0))
    events.extend(engine.apply(3, {"action": "reveal_trump", "cards": []}, receivedAt=100.0))
    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert declared[0]["data"]["seat"] == 0
    assert declared[0]["data"]["suit"] == "D"


def test_timeout_auto_skips_pending_and_clears_deadline():
    engine = engineOf(seed=42, level_start=7)
    engine.start()
    _setHands(engine, {0: cards("S7#0", "S7#1")})
    engine.setBidDeadline(1234.5)
    assert engine.public_state(0)["bid"]["deadline"] == 1234.5
    engine.apply(
        0,
        {"action": "reveal_trump", "cards": ["S7#0", "S7#1"]},
        receivedAt=1.0,
    )
    events = engine.autoSkipPendingBids(receivedAt=10.0, reason="turn_timeout")
    submitted = [event for event in events if event["type"] == "event.bid_submitted"]
    autos = [event for event in events if event["type"] == "event.auto_action"]
    assert len(submitted) == 3
    assert [event["data"]["seat"] for event in submitted] == [1, 2, 3]
    assert all(event["data"]["mode"] == "skip" for event in submitted)
    assert len(autos) == 3
    assert all(
        event["data"]["reason"] == "turn_timeout"
        and event["data"]["action"] == "reveal_trump"
        and event["data"]["cards"] == []
        for event in autos
    )
    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert len(declared) == 1
    assert declared[0]["data"]["seat"] == 0
    assert declared[0]["data"]["mode"] == "reveal"
    assert engine.phase == PHASE_BOTTOM
    assert engine.round.bid_deadline is None
    assert engine.public_state(0)["bid"] is None
    # 无待提交座位时再次自动超时是空操作
    assert engine.autoSkipPendingBids(receivedAt=20.0) == []


def test_bury_must_return_exact_count():
    engine = engineOf(seed=42)
    engine.start()
    for seat in list(engine.round.bidding.pendingSeats()):
        options = engine.legal_actions(seat)["actions"]
        pick = next((item for item in options if item["cards"]), options[-1])
        engine.apply(seat, {"action": pick["action"], "cards": pick["cards"]})
    assert engine.phase == PHASE_BOTTOM
    dealer = engine.currentTurn()
    hand = engine.round.hands[dealer]
    with pytest.raises(EngineError) as error:
        engine.apply(dealer, {"action": "bury_bottom", "cards": [card.id for card in hand[:3]]})
    assert error.value.code == "BAD_BURY"


def test_pass_is_not_a_legal_action():
    engine = engineOf(seed=42)
    engine.start()
    with pytest.raises(EngineError) as error:
        engine.apply(0, {"action": "pass", "cards": []})
    assert error.value.code == "PASS_NOT_ALLOWED"


def test_no_bid_option_available_with_revealable_cards():
    engine = engineOf(seed=4)
    engine.start()
    options = engine.legal_actions(0)["actions"]
    skip = next(item for item in options if not item["cards"])
    assert skip == {"action": "reveal_trump", "cards": [], "label": "不亮主"}
    events = engine.apply(0, {"action": skip["action"], "cards": skip["cards"]}, receivedAt=1.0)
    assert _types(events) == ["event.bid_submitted"]
    assert events[0]["data"]["label"] == "不亮主"
    assert engine.currentTurn() is None


def test_flip_trump_when_nobody_reveals():
    """无人亮主 → 翻底定主，且翻底者不因此坐庄（07 §1.3）；扣底后进入出牌。"""
    engine = engineOf(seed=42)
    engine.start()
    baseDealer = engine.round.base_dealer
    events: list[dict] = []
    for seat in list(engine.round.bidding.pendingSeats()):
        options = engine.legal_actions(seat)["actions"]
        skip = next(item for item in options if not item["cards"])
        assert skip["label"] == "不亮主"
        events.extend(engine.apply(seat, {"action": skip["action"], "cards": []}))

    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert len(declared) == 1
    assert declared[0]["data"]["mode"] == "flip"
    assert declared[0]["data"]["seat"] is None
    assert engine.round.dealer_seat == baseDealer
    assert engine.phase == PHASE_BOTTOM
    assert engine.round.trump is not None

    # 四家表态后庄家扣底，进入出牌且 leader 拿到合法出牌动作（无卡死）
    dealer = engine.currentTurn()
    assert dealer == baseDealer
    hand = engine.round.hands[dealer]
    events.extend(
        engine.apply(
            dealer,
            {"action": "bury_bottom", "cards": [card.id for card in hand[: engine.round.bottom_size]]},
        )
    )
    assert engine.phase == PHASE_PLAY
    assert "event.bottom_buried" in _types(events)
    plays = engine.legal_actions(dealer)["actions"]
    assert plays and all(item["action"] == "play" for item in plays)


def test_same_seed_replays_identically():
    first = engineOf(seed=2026)
    first.start()
    firstEvents = autoPlayRound(first)

    second = engineOf(seed=2026)
    second.start()
    secondEvents = autoPlayRound(second)

    assert _types(firstEvents) == _types(secondEvents)
    assert [event["cards"] for event in firstEvents] == [event["cards"] for event in secondEvents]
    assert first.settlement()["detail"]["total"] == second.settlement()["detail"]["total"]


def test_next_round_continues_session():
    engine = engineOf(seed=42)
    engine.start()
    autoPlayRound(engine)
    first = engine.settlement()
    engine.nextRound()
    assert engine.round.round_no == 2
    assert engine.round.dealer_seat == first["detail"]["next_dealer_seat"]
    autoPlayRound(engine)
    assert engine.settlement()["round_no"] == 2
    assert engine.session.round_no == 2


def test_second_round_bid_does_not_change_rotation_dealer():
    engine = engineOf(seed=42)
    engine.start()
    autoPlayRound(engine)
    nextDealer = engine.session.dealer_seat
    engine.nextRound()
    assert engine.round.round_no == 2
    assert engine.round.base_dealer == nextDealer
    target = (nextDealer + 1) % 4
    _setHands(engine, {target: cards("JOKER_BIG#0", "JOKER_BIG#1")})
    engine.apply(
        target,
        {"action": "reveal_trump", "cards": ["JOKER_BIG#0", "JOKER_BIG#1"]},
        receivedAt=1.0,
    )
    events: list[dict] = []
    for seat in range(4):
        if seat == target:
            continue
        events.extend(engine.apply(seat, {"action": "reveal_trump", "cards": []}, receivedAt=2.0))
    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert len(declared) == 1
    assert declared[0]["data"]["seat"] == target
    assert declared[0]["data"]["no_trump"] is True
    # 后续局亮主不改庄：仍由 session 轮庄庄家坐庄
    assert engine.round.dealer_seat == nextDealer
    dealerEvent = next(event for event in events if event["type"] == "event.dealer_changed")
    assert dealerEvent["data"]["dealer_seat"] == nextDealer


def test_match_ends_after_winning_on_ace():
    """打 A 且庄家方保庄升级 → 过 A 收场（07 §1.9、§1.10）。"""
    engine = engineOf(seed=11, level_start=14)
    engine.start()
    autoPlayRound(engine)
    for _ in range(20):
        if engine.is_finished():
            break
        engine.nextRound()
        autoPlayRound(engine)
    assert engine.is_finished() is True
    assert engine.phase == PHASE_MATCH_END
    assert engine.settlement()["match_over"] is True
    assert engine.settlement()["match_end_reason"] == "pass_ace"
    with pytest.raises(EngineError):
        engine.nextRound()


def test_three_decks_use_ten_card_bottom():
    engine = engineOf(seed=5, decks=3)
    assert engine.shape["bottom"] == 10
    assert engine.shape["per_hand"] == 38
    engine.start()
    assert engine.round.bottom_size == 10
    assert len(engine.round.hands[0]) == 38


def test_forced_illegal_bottom_is_rejected_at_startup():
    """用例 25：3 副 4 人强制底 12 → 150 张分不均，拒绝开局。"""
    with pytest.raises(EngineError) as error:
        engineOf(seed=5, decks=3, bottom_count=12)
    assert error.value.code == "RULE_CONFIG_INVALID"


def test_six_players_not_supported_yet():
    with pytest.raises(EngineError) as error:
        engineOf(seed=5, players=6, decks=3)
    assert error.value.code == "RULE_PLAYERS_INVALID"


def test_one_deck_disables_no_trump():
    """1 副牌去王：亮王无主被关掉，只能亮花色（07 §1.11）。"""
    engine = ShuangkouEngine(params=paramsOf(decks=1, no_trump_enabled=True), seed=3)
    assert engine.decks == 1
    assert engine.no_trump_enabled is False
    assert engine.shape["jokers"] == 0
    assert engine.shape["bottom"] == 4
