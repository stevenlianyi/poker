"""升级(双扣) 引擎整局流程（07 §1、§5.1；契约见 03 §5.3）。

覆盖：发牌 → 亮主 → 扣底 → 出牌 → 结算的事件链、快照隐私边界、
同 seed 重放一致、连打多局与过 A 收场。
"""

from __future__ import annotations

import pytest

from game.base import PHASE_MATCH_END, PHASE_SETTLE, EngineError
from game.families.shuangkou.engine import PHASE_BID, PHASE_BOTTOM, PHASE_PLAY, ShuangkouEngine
from tests.game.shuangkouFixture import autoPlayRound, engineOf, paramsOf


def _types(events) -> list[str]:
    return [event["type"] for event in events]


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
    assert sum(settlement["score_delta"]) == detail["promote"]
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


def test_bury_must_return_exact_count():
    engine = engineOf(seed=42)
    engine.start()
    for _ in range(4):
        seat = engine.currentTurn()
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
        engine.apply(engine.currentTurn(), {"action": "pass", "cards": []})
    assert error.value.code == "PASS_NOT_ALLOWED"


def test_no_bid_option_advances_with_revealable_cards():
    """手里有可亮牌时仍可「不亮主」：复用 reveal_trump + 空牌并推进 bid_turn。"""
    engine = engineOf(seed=4)
    engine.start()
    assert engine.currentTurn() == 0
    options = engine.legal_actions(0)["actions"]
    assert any(item["cards"] for item in options)  # 本局 0 号手里确实有可亮牌
    skip = next(item for item in options if not item["cards"])
    assert skip == {"action": "reveal_trump", "cards": [], "label": "不亮主"}
    events = engine.apply(0, {"action": skip["action"], "cards": skip["cards"]})
    assert engine.currentTurn() == 1
    assert _types(events) == ["event.turn_changed"]


def test_no_bid_option_available_without_revealable_cards():
    """手里无可亮牌时仍有「不亮主」，空牌提交按 BID_SKIP 推进 bid_turn。"""
    engine = engineOf(seed=20)
    engine.start()
    assert engine.currentTurn() == 0
    options = engine.legal_actions(0)["actions"]
    assert [item["label"] for item in options] == ["不亮主"]
    events = engine.apply(0, {"action": "reveal_trump", "cards": []})
    assert engine.currentTurn() == 1
    assert _types(events) == ["event.turn_changed"]


def test_flip_trump_when_nobody_reveals():
    """无人亮主 → 翻底定主，且翻底者不因此坐庄（07 §1.3）；扣底后进入出牌。"""
    engine = engineOf(seed=42)
    engine.start()
    baseDealer = engine.round.base_dealer
    events: list[dict] = []
    for _ in range(4):
        seat = engine.currentTurn()
        options = engine.legal_actions(seat)["actions"]
        skip = next(item for item in options if not item["cards"])
        assert skip["label"] == "不亮主"
        events.extend(engine.apply(seat, {"action": skip["action"], "cards": []}))

    declared = [event for event in events if event["type"] == "event.trump_declared"]
    assert declared and declared[0]["data"]["mode"] == "flip"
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
