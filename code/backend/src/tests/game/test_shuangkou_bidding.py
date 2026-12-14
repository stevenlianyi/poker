"""升级(双扣) 亮主 / 反主 / 翻底定主（07 §1.3、§1.11）。

覆盖：

- 单张 / 对级牌亮主，同花色更多张数可反，同张数比花色（`♠ > ♥ > ♣ > ♦`）；
- 亮王为无主、压过任何花色、花色不可反王、两个无主局以张数反；
- 无人亮主时翻底定主（大王/小王/黑桃/红桃/梅花/方片序），翻出王即无主；
- 1 副牌去王时不能亮王。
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
    candidates,
    flipTrump,
)
from tests.game.shuangkouFixture import cards


def _state(level: int = 7, decks: int = 2, allowCounter: bool = True,
           noTrump: bool = True) -> BiddingState:
    return BiddingState(level, decks, allowCounter=allowCounter, noTrumpEnabled=noTrump)


def test_single_level_card_reveals_suit():
    state = _state(7)
    hand = cards("S7#0", "H3#0")
    record = state.apply(0, cards("S7#0"))
    assert record["mode"] == BID_REVEAL
    assert record["suit"] == "S"
    assert record["count"] == 1
    result = state.result(0)
    assert result == {
        "level": 7,
        "suit": "S",
        "mode": BID_REVEAL,
        "no_trump": False,
        "dealerSeat": 0,
        "declared_by": 0,
    }


def test_pair_of_level_cards_counters_single():
    """同花色对级牌可以反单张亮主（07 §1.3「用更多张数反主」）。"""
    state = _state(7)
    state.apply(0, cards("S7#0"))
    assert state.apply(1, cards("S7#0", "S7#1"))["mode"] == BID_COUNTER
    assert state.current["count"] == 2


def test_higher_suit_counters_same_count():
    """同张数比花色：♠ > ♥ > ♣ > ♦（07 §1.3）。"""
    state = _state(7)
    state.apply(0, cards("D7#0"))
    assert state.apply(1, cards("C7#0"))["mode"] == BID_COUNTER
    with pytest.raises(EngineError) as error:
        state.apply(2, cards("D7#1"))
    assert error.value.code == "BAD_TRUMP"


def test_joker_reveal_is_no_trump_and_beats_any_suit():
    """亮王为无主、压过任何花色亮主（07 §1.3）。"""
    state = _state(7)
    state.apply(0, cards("S7#0", "S7#1"))
    record = state.apply(1, cards("JOKER_BIG#0"))
    assert record["mode"] == BID_COUNTER
    assert record["no_trump"] is True
    assert record["suit"] is None
    assert state.result(1)["suit"] is None
    assert state.result(1)["no_trump"] is True


def test_suit_cannot_counter_joker():
    """花色不可反王（07 §1.3）。"""
    state = _state(7)
    state.apply(0, cards("JOKER_SMALL#0"))
    with pytest.raises(EngineError) as error:
        state.apply(1, cards("S7#0", "S7#1"))
    assert error.value.code == "BAD_TRUMP"


def test_two_jokers_counter_one_joker():
    """两个无主局之间以张数更多者反（1 张王 → 2 张王）。"""
    state = _state(7)
    state.apply(0, cards("JOKER_SMALL#0"))
    record = state.apply(1, cards("JOKER_BIG#0", "JOKER_BIG#1"))
    assert record["mode"] == BID_COUNTER
    assert record["count"] == 2


def test_counter_disabled_keeps_first_reveal():
    state = _state(7, allowCounter=False)
    state.apply(0, cards("S7#0"))
    with pytest.raises(EngineError) as error:
        state.apply(1, cards("H7#0", "H7#1"))
    assert error.value.code == "BAD_TRUMP"


def test_non_level_card_cannot_reveal():
    state = _state(7)
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("S8#0"))
    assert error.value.code == "BAD_TRUMP"


def test_mixed_suits_cannot_reveal_together():
    state = _state(7)
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("S7#0", "H7#0"))
    assert error.value.code == "BAD_TRUMP"


def test_no_joker_reveal_when_deck_has_no_jokers():
    """1 副牌去王：不可亮王无主（07 §1.11）。"""
    state = _state(7, decks=1, noTrump=False)
    assert candidates(cards("JOKER_BIG#0"), 7, noTrumpEnabled=False) == []
    with pytest.raises(EngineError) as error:
        state.apply(0, cards("JOKER_BIG#0"))
    assert error.value.code == "BAD_TRUMP"


def test_skip_records_no_trump():
    state = _state(7)
    record = state.apply(0, [])
    assert record["mode"] == BID_SKIP
    assert state.current is None
    result = state.result(2)
    assert result["suit"] is None
    assert result["mode"] == BID_FLIP
    assert result["dealerSeat"] == 2


def test_skip_option_uses_no_bid_label_and_reuses_reveal_trump():
    """「不亮主」文案带对象，与拱猪「不亮牌」区分；复用 reveal_trump + 空牌（05 §4.5.2）。"""
    state = _state(7)
    assert state.skipOption() == {"action": "reveal_trump", "cards": [], "label": "不亮主"}


def test_options_enumerate_singles_pairs_and_jokers():
    state = _state(7)
    hand = cards("S7#0", "S7#1", "H7#0", "JOKER_BIG#0")
    labels = [option["label"] for option in state.options(hand)]
    assert any("♠7" in label for label in labels)
    assert any("♥7" in label for label in labels)
    assert any("亮王" in label for label in labels)
    # 单张与对子都要给（同花色两张 = 单张 + 对子两条）
    assert len(state.options(hand)) == 4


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
