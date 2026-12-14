"""升级(双扣) 牌型识别（07 §1.5）：单张 / 对子 / 拖拉机 / 甩牌 / 混组。

- 对子必须**同花色同点数**；主牌里的「一对小王」也是对子；
- 拖拉机按组内牌力序相邻，同级别可有多组（4 副 `AAAA+KKKK` = 8 张）；
- 甩牌 = 同组多组牌（单/对/拖拉机混合），跨组只能垫牌（`mixed`）。
"""

from __future__ import annotations

from game.families.shuangkou.patterns import (
    PATTERN_MIXED,
    PATTERN_PAIR,
    PATTERN_SINGLE,
    PATTERN_THROW,
    PATTERN_TRACTOR,
    components,
    isLeadPattern,
    patternOf,
    smallestComponent,
)
from tests.game.shuangkouFixture import cards, trumpOf


def test_single_and_pair():
    trump = trumpOf(7, "S")
    assert patternOf(cards("SA#0"), trump).kind == PATTERN_SINGLE
    assert patternOf(cards("SA#0", "SA#1"), trump).kind == PATTERN_PAIR
    # 同点数不同花色不是对子
    assert patternOf(cards("SA#0", "HA#0"), trump).kind != PATTERN_PAIR


def test_joker_pair_is_pair():
    trump = trumpOf(7, None)
    pattern = patternOf(cards("JOKER_BIG#0", "JOKER_BIG#1"), trump)
    assert pattern.kind == PATTERN_PAIR
    assert pattern.is_trump is True


def test_tractor_requires_consecutive_ranks():
    trump = trumpOf(7, "S")
    consecutive = cards("SA#0", "SA#1", "SK#0", "SK#1")
    assert patternOf(consecutive, trump).kind == PATTERN_TRACTOR
    gap = cards("SA#0", "SA#1", "SQ#0", "SQ#1")  # A、Q 之间隔了 K
    assert patternOf(gap, trump).kind != PATTERN_TRACTOR


def test_level_cards_break_tractor_when_level_is_seven():
    """♦7♦7♦8♦8：级牌非 7 时是方片拖拉机；级牌 = 7 且有主时 ♦7 是主牌，混组为 MIXED。"""
    normal = trumpOf(2, "S")
    assert patternOf(cards("D7#0", "D7#1", "D8#0", "D8#1"), normal).kind == PATTERN_TRACTOR

    levelSeven = trumpOf(7, "S")
    assert patternOf(cards("D7#0", "D7#1", "D8#0", "D8#1"), levelSeven).kind == PATTERN_MIXED


def test_multi_pair_per_rank_in_four_decks():
    """4 副牌同一级别可有多组对子：AAAA+KKKK = 4 组对子 = 8 张拖拉机。"""
    trump = trumpOf(7, "S", decks=4)
    combo = cards(
        "SA#0", "SA#1", "SA#2", "SA#3",
        "SK#0", "SK#1", "SK#2", "SK#3",
        decks=4,
    )
    pattern = patternOf(combo, trump)
    assert pattern.kind == PATTERN_TRACTOR
    assert pattern.count == 8
    assert pattern.pairs == 4


def test_two_pairs_of_same_rank_is_not_tractor():
    """两副「副级牌」对子（♥7♥7 + ♣7♣7）同档位，不构成拖拉机，只能算甩牌。"""
    trump = trumpOf(7, "S")
    combo = cards("H7#0", "H7#1", "C7#0", "C7#1")
    pattern = patternOf(combo, trump)
    assert pattern.kind == PATTERN_THROW
    assert pattern.pairs == 2


def test_throw_is_same_group_multiple_components():
    trump = trumpOf(2, "H")
    throw = cards("SA#0", "SK#0", "SQ#0")
    pattern = patternOf(throw, trump)
    assert pattern.kind == PATTERN_THROW
    assert pattern.count == 3
    assert isLeadPattern(pattern) is True


def test_mixed_groups_are_not_a_lead_pattern():
    trump = trumpOf(2, "H")
    mixed = cards("SA#0", "HA#0")
    pattern = patternOf(mixed, trump)
    assert pattern.kind == PATTERN_MIXED
    assert isLeadPattern(pattern) is False


def test_components_split_pairs_and_singles():
    trump = trumpOf(2, "H")
    combo = cards("SA#0", "SA#1", "SK#0")
    units = components(combo, trump)
    assert sorted(unit["kind"] for unit in units) == [PATTERN_PAIR, PATTERN_SINGLE]


def test_smallest_component_of_throw_is_lowest_card():
    """甩牌被管住时改出的最小组合：♠A♠K♠Q → ♠Q（07 §5.4 用例 4）。"""
    trump = trumpOf(2, "H")
    forced = smallestComponent(cards("SA#0", "SK#0", "SQ#0"), trump)
    assert [card.key for card in forced] == ["SQ"]


def test_smallest_component_prefers_lowest_pair():
    trump = trumpOf(2, "H")
    forced = smallestComponent(cards("S3#0", "S3#1", "SK#0"), trump)
    assert sorted(card.key for card in forced) == ["S3", "S3"]
