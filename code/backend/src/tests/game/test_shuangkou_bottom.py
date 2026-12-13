"""升级(双扣) 底牌张数与底分（07 §1.1、§1.4；07 §5.4 用例 23–25）。

底牌张数算法：`B = 4N` 向下调到 `(牌数 − B) % 人数 == 0` 且 `B ≥ 4`，
调不到下方才向上调；算不出或配置非法则拒绝开局。
"""

from __future__ import annotations

import pytest

from game.base import EngineError
from game.families.shuangkou.bottom import (
    BOTTOM_MIN,
    bottomScore,
    bottomSize,
    buildShuangkouDeck,
    cardPoints,
    checkBottom,
    deckCount,
)
from tests.game.shuangkouFixture import cards

# 07 §1.1 的底牌算法表：副数 → (牌数, 实取底牌, 每人手牌)
BOTTOM_TABLE = [
    (1, 52, 4, 12),
    (2, 108, 8, 25),
    (3, 162, 10, 38),
    (4, 216, 16, 50),
]


@pytest.mark.parametrize("decks,total,bottom,perHand", BOTTOM_TABLE)
def test_bottom_table(decks: int, total: int, bottom: int, perHand: int) -> None:
    """底牌算法表（1/2/3/4 副 4 人）。"""
    shape = checkBottom(decks, 4)
    assert shape["total"] == total
    assert shape["bottom"] == bottom
    assert shape["per_hand"] == perHand
    assert (shape["total"] - shape["bottom"]) % 4 == 0
    assert shape["bottom"] >= BOTTOM_MIN


def test_three_decks_four_players_auto_bottom_is_ten():
    """3 副 4 人（162 张）：自动算底 10、每人 38（07 §5.4 用例 23）。"""
    assert bottomSize(3, 4) == 10
    assert checkBottom(3, 4)["per_hand"] == 38


def test_four_decks_four_players_auto_bottom_is_sixteen():
    """4 副 4 人（216 张）：自动算底 16、每人 50（07 §5.4 用例 24）。"""
    assert bottomSize(4, 4) == 16
    assert checkBottom(4, 4)["per_hand"] == 50


def test_forced_twelve_bottom_on_three_decks_is_rejected():
    """3 副 4 人强制底 12：150 张分不均，配置非法、拒绝开局（07 §5.4 用例 25）。"""
    with pytest.raises(EngineError) as error:
        checkBottom(3, 4, 12)
    assert error.value.code == "RULE_CONFIG_INVALID"
    assert "无法均分" in error.value.message


def test_forced_bottom_below_min_is_rejected():
    with pytest.raises(EngineError) as error:
        checkBottom(2, 4, 3)
    assert error.value.code == "RULE_CONFIG_INVALID"


def test_deck_sizes_and_jokers():
    """1 副去王（52 张、不可亮王无主），2 副起 54N。"""
    assert deckCount(1) == 52
    assert deckCount(2) == 108
    assert deckCount(3) == 162
    assert deckCount(4) == 216
    assert len(buildShuangkouDeck(1)) == 52
    assert not any(card.isJoker for card in buildShuangkouDeck(1))
    assert checkBottom(1, 4)["jokers"] == 0
    assert checkBottom(2, 4)["jokers"] == 4
    assert len(buildShuangkouDeck(2)) == 108


def test_invalid_decks_and_players_rejected():
    with pytest.raises(EngineError) as error:
        checkBottom(5, 4)
    assert error.value.code == "RULE_DECKS_INVALID"
    with pytest.raises(EngineError) as error:
        checkBottom(2, 6)
    assert error.value.code == "RULE_PLAYERS_INVALID"


def test_point_cards_and_bottom_score():
    """底分 = 新底牌里 5/10/K 的合计（07 §1.4 第 3 条）。"""
    hand = cards("S5#0", "H10#0", "CK#0", "SA#0", "D3#0", "SJ#0")
    assert [cardPoints(card) for card in hand] == [5, 10, 10, 0, 0, 0]
    assert bottomScore(hand) == 25
    assert bottomScore(cards("SA#0", "SK#0")) == 10
    assert bottomScore(cards("SA#0", "SQ#0")) == 0


def test_full_deck_points_is_hundred_per_deck():
    """每副 100 分：4×5 + 4×10 + 4×K（07 §1.1）。"""
    deck = buildShuangkouDeck(2)
    assert bottomScore(deck) == 200
