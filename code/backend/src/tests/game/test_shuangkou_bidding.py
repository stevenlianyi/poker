"""升级(双扣) 亮主四家同时竞拍（07 §1.3、§1.11；04 §9.5/§9.6，U7）。

覆盖：

- 权重表 1 张级牌 < 小王 < 大王 < 同花色 2 张级牌 < 2 张小王 < 2 张大王；
- 单张级牌之间不看花色，1 小 + 1 大不构成亮主组合；
- 每家只提交一次、提交后无选项；未提交座位拿到全部合法组合 + 不亮主（不按当前最高过滤）；
- 同权重按服务端收包时间早者胜，时间相同按服务端收包顺序回退；
- `allow_counter=false` 第一笔有效亮主生效，其余只能不亮主；
- 无人亮主翻底定主（大王/小王/黑桃/红桃/梅花/方片序），翻出王即无主。
"""

from __future__ import annotations

import pytest

from game.base import EngineError
from game.families.shuangkou.bidding import (
    BID_COUNTER,
    BID_FLIP,
    BID_REVEAL,
    BID_SKIP,
    BiddingState,
    candidateWeight,
    candidates,
    flipTrump,
)
from tests.game.shuangkouFixture import cards


def _state(level: int = 7, decks: int = 2, allowCounter: bool = True,
           noTrump: bool = True) -> BiddingState:
    return BiddingState(level, decks, allowCounter=allowCounter, noTrumpEnabled=noTrump)


def _entry(hand, ids: tuple[str, ...]):
    table = {tuple(card.id for card in item["cards"]): item for item in hand}
    return table[ids]


def test_weight_table_matches_07_1_3():
    """权重从低到高：1 张级牌 < 小王 < 大王 < 同花色 2 张级牌 < 2 张小王 < 2 张大王。"""
    hand = candidates(
        cards(
            "S7#0", "S7#1",
            "JOKER_SMALL#0", "JOKER_SMALL#1",
            "JOKER_BIG#0", "JOKER_BIG#1",
        ),
        7,
    )
    assert candidateWeight(_entry(hand, ("S7#0",))) == 1
    assert candidateWeight(_entry(hand, ("JOKER_SMALL#0",))) == 2
    assert candidateWeight(_entry(hand, ("JOKER_BIG#0",))) == 3
    assert candidateWeight(_entry(hand, ("S7#0", "S7#1"))) == 4
    assert candidateWeight(_entry(hand, ("JOKER_SMALL#0", "JOKER_SMALL#1"))) == 5
    assert candidateWeight(_entry(hand, ("JOKER_BIG#0", "JOKER_BIG#1"))) == 6


def test_candidates_pair_requires_same_joker_rank():
    """1 小 + 1 大不构成亮主组合，候选只给单张；同点王对才出现。"""
    hand = candidates(cards("JOKER_SMALL#0", "JOKER_BIG#0"), 7)
    pairs = [item for item in hand if item["count"] == 2]
    assert pairs == []
    assert {tuple(card.id for card in item["cards"]) for item in hand} == {
        ("JOKER_SMALL#0",),
        ("JOKER_BIG#0",),
    }


def test_single_level_cards_have_same_weight_without_suit():
    """花色 ♠>♥>♣>♦ 不参与亮主比较：同为单张级牌时只看服务端收包时间。"""
    state = _state(7)
    state.apply(0, cards("S7#0"), receivedAt=20.0)
    state.apply(1, cards("D7#0"), receivedAt=10.0)
    assert state.current["seat"] == 1
    assert state.current["suit"] == "D"
    assert state.current["weight"] == 1

    state = _state(7)
    state.apply(0, cards("D7#0"), receivedAt=10.0)
    state.apply(1, cards("S7#0"), receivedAt=20.0)
    assert state.current["seat"] == 0
    assert state.current["suit"] == "D"


def test_higher_weight_wins_even_when_received_later():
    chain = [
        (("S7#0",), 1),
        (("JOKER_SMALL#0",), 2),
        (("JOKER_BIG#0",), 3),
        (("S7#0", "S7#1"), 4),
        (("JOKER_SMALL#0", "JOKER_SMALL#1"), 5),
        (("JOKER_BIG#0", "JOKER_BIG#1"), 6),
    ]
    for low, high in zip(chain, chain[1:]):
        state = _state(7)
        lowRecord = state.apply(0, cards(*low[0]), receivedAt=2.0)
        highRecord = state.apply(1, cards(*high[0]), receivedAt=1.0)
        assert lowRecord["weight"] == low[1]
        assert highRecord["weight"] == high[1]
        assert state.current["seat"] == 1
        assert state.current["weight"] == high[1]


def test_equal_weight_earlier_server_time_wins():
    """同权重按服务端收到该提交的时间早者胜（不看花色/提交先后）。"""
    state = _state(7)
    state.apply(0, cards("D7#0", "D7#1"), receivedAt=30.0)
    state.apply(1, cards("S7#0", "S7#1"), receivedAt=20.0)
    assert state.current["seat"] == 1
    assert state.current["suit"] == "S"


def test_equal_weight_equal_time_falls_back_to_receive_order():
    """服务端收包时间完全相同 → 按服务端收包顺序早者胜。"""
    state = _state(7)
    state.apply(0, cards("D7#0"), receivedAt=10.0)
    state.apply(1, cards("S7#0"), receivedAt=10.0)
    assert state.current["seat"] == 0


def test_mixed_small_and_big_joker_is_rejected():
    state = _state(7)
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("JOKER_SMALL#0", "JOKER_BIG#0"))
    assert error.value.code == "BAD_TRUMP"
    assert state.submitted == set()
    assert state.current is None


def test_mixed_suits_cannot_reveal_together():
    state = _state(7)
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("S7#0", "H7#0"))
    assert error.value.code == "BAD_TRUMP"


def test_non_level_card_cannot_reveal():
    state = _state(7)
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("S8#0"))
    assert error.value.code == "BAD_TRUMP"


def test_no_joker_reveal_when_deck_has_no_jokers():
    """1 副牌去王：不可亮王无主（07 §1.11）。"""
    state = _state(7, decks=1, noTrump=False)
    assert candidates(cards("JOKER_BIG#0"), 7, noTrumpEnabled=False) == []
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("JOKER_BIG#0"))
    assert error.value.code == "BAD_TRUMP"


def test_each_seat_submits_once_and_has_no_actions_afterwards():
    state = _state(7)
    hand = cards("S7#0", "S7#1", "H7#0", "JOKER_BIG#0")
    record = state.apply(0, cards("S7#0"), receivedAt=1.0)
    assert record["mode"] == BID_REVEAL
    assert state.submitted == {0}
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("H7#0"), receivedAt=2.0)
    assert error.value.code == "BAD_ACTION"
    with pytest.raises(EngineError) as error:
        state.apply(0, [], receivedAt=2.0)
    assert error.value.code == "BAD_ACTION"
    assert state.options(hand, 0, state.submitted, state.current) == []


def test_options_include_all_combinations_not_filtered_by_current():
    """未提交座位拿到全部合法组合 + 不亮主，不按当前最高组合过滤（07 §1.3）。"""
    state = _state(7)
    state.apply(0, cards("S7#0"), receivedAt=1.0)
    hand = cards("S7#0", "S7#1", "H7#0", "JOKER_BIG#0")
    options = state.options(hand, 1, state.submitted, state.current)
    labels = [item["label"] for item in options]
    assert any("♥7" in label for label in labels)
    assert any("♠7" in label and "一对" in label for label in labels)
    assert any("亮王" in label for label in labels)
    assert options[-1] == state.skipOption()
    assert all(item["action"] == "counter_trump" for item in options[:-1])
    # 未提交座位的候选不受「当前最高」过滤
    assert len(options) == 5


def test_skip_option_uses_no_bid_label_and_reuses_reveal_trump():
    """「不亮主」文案带对象，与拱猪「不亮牌」区分；复用 reveal_trump + 空牌（05 §4.5.2）。"""
    state = _state(7)
    assert state.skipOption() == {"action": "reveal_trump", "cards": [], "label": "不亮主"}


def test_skip_records_no_trump_and_all_skip_results_in_flip():
    state = _state(7)
    for seat in range(4):
        record = state.apply(seat, [], receivedAt=float(seat))
        assert record["mode"] == BID_SKIP
    assert state.isComplete()
    assert state.current is None
    assert state.pendingSeats() == []
    result = state.result(2)
    assert result == {
        "level": 7,
        "suit": None,
        "mode": BID_FLIP,
        "no_trump": True,
        "dealerSeat": 2,
        "declared_by": None,
    }


def test_allow_counter_false_first_valid_reveal_wins_and_rest_only_skip():
    state = _state(7, allowCounter=False)
    hand = cards("H7#0", "H7#1", "JOKER_BIG#0")
    assert any(item["cards"] for item in state.options(hand, 1, state.submitted, state.current))
    state.apply(0, [], receivedAt=1.0)
    assert state.current is None
    first = state.apply(1, cards("S7#0"), receivedAt=2.0)
    assert first["mode"] == BID_REVEAL
    assert state.current["seat"] == 1
    assert state.options(hand, 2, state.submitted, state.current) == [state.skipOption()]
    with pytest.raises(EngineError) as error:
        state.apply(2, cards("JOKER_BIG#0"), receivedAt=3.0)
    assert error.value.code == "BAD_TRUMP"
    assert state.apply(2, [], receivedAt=3.0)["mode"] == BID_SKIP


def test_first_valid_reveal_mode_and_later_winner_is_counter():
    state = _state(7)
    first = state.apply(0, cards("D7#0"), receivedAt=20.0)
    second = state.apply(1, cards("S7#0"), receivedAt=10.0)
    assert first["mode"] == BID_REVEAL
    assert second["mode"] == BID_COUNTER
    assert state.current["seat"] == 1
    assert state.current["mode"] == BID_COUNTER
    result = state.result(3)
    assert result["mode"] == BID_COUNTER
    assert result["declared_by"] == 1
    assert result["suit"] == "S"


def test_lower_later_submission_keeps_first_winner_mode_reveal():
    state = _state(7)
    first = state.apply(0, cards("JOKER_BIG#0"), receivedAt=1.0)
    state.apply(1, cards("S7#0"), receivedAt=2.0)
    assert first["mode"] == BID_REVEAL
    assert state.current["seat"] == 0
    assert state.result(0)["mode"] == BID_REVEAL
    assert state.result(0)["no_trump"] is True


def test_flip_trump_priority():
    """翻底定主：大王 / 小王 / 黑桃 / 红桃 / 梅花 / 方片（07 §1.3）。"""
    bottom = cards("D3#0", "C4#0", "H5#0", "S6#0")
    assert flipTrump(bottom, 7)["suit"] == "S"
    bottom = cards("D3#0", "C4#0", "H5#0")
    assert flipTrump(bottom, 7)["suit"] == "H"
    bottom = cards("D3#0", "C4#0")
    assert flipTrump(bottom, 7)["suit"] == "C"
    bottom = cards("D3#0")
    assert flipTrump(bottom, 7)["suit"] == "D"


def test_flip_trump_joker_means_no_trump():
    bottom = cards("D3#0", "JOKER_SMALL#0", "S6#0")
    result = flipTrump(bottom, 7)
    assert result["suit"] is None
    assert result["no_trump"] is True
    assert result["card"] == "JOKER_SMALL#0"


def test_flip_trump_big_joker_wins_priority():
    bottom = cards("JOKER_SMALL#0", "JOKER_BIG#0")
    result = flipTrump(bottom, 7)
    assert result["card"] == "JOKER_BIG#0"
    assert result["no_trump"] is True


def test_flip_trump_ignores_jokers_when_disabled():
    """去王场景（1 副牌）翻底只认花色。"""
    bottom = cards("JOKER_BIG#0", "H5#0")
    result = flipTrump(bottom, 7, noTrumpEnabled=False)
    assert result["suit"] == "H"
    assert result["no_trump"] is False
