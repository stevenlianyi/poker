"""掼蛋 11 种牌型识别（07 §3.3；金用例 11、36、37、38；三带一已取消）。

`solve()` 取「能成立且最大」的解，因此同一组牌可能同时符合多种牌型时一律取最强的一档
（全同花的顺子必然是同花顺），断言时按「至少是某个牌型 + 关键点数」校验。
"""

from __future__ import annotations

import pytest

from game.families.guandan.patterns import (
    KIND_BOMB,
    KIND_CONSECUTIVE_PAIRS,
    KIND_FOUR_TWO,
    KIND_JOKER_BOMB,
    KIND_PAIR,
    KIND_SINGLE,
    KIND_STEEL_PLATE,
    KIND_STRAIGHT,
    KIND_STRAIGHT_FLUSH,
    KIND_TRIPLE,
    KIND_TRIPLE_PAIR,
    LEVEL_POWER,
    isWildCard,
    levelRank,
    powerRank,
)
from game.families.guandan.follow import enumerateLeads
from game.families.guandan.wild import solve
from tests.game.guandanFixture import cards

LEVEL = 10  # 打 10：红桃 10 是逢人配，其余点数按原点数入序列


def test_single_pair_triple() -> None:
    assert solve(cards("S3#0"), LEVEL).kind == KIND_SINGLE
    pair = solve(cards("S7#0", "H7#0"), LEVEL)
    assert pair.kind == KIND_PAIR and pair.count == 2
    triple = solve(cards("S7#0", "H7#0", "C7#0"), LEVEL)
    assert triple.kind == KIND_TRIPLE and triple.natural_rank == 7


def test_level_two_maps_to_rank_15_and_heart_two_is_wild() -> None:
    """打 2：2 在牌堆里是 rank 15，级牌档位最高，红桃 2 是逢人配。"""
    assert levelRank(2) == 15 and levelRank(10) == 10
    assert powerRank(15, 2) == LEVEL_POWER > powerRank(14, 2)
    assert powerRank(15, 10) == 2  # 打 10 时 2 是普通最小牌
    assert isWildCard(cards("H2#0")[0], 2) is True
    assert isWildCard(cards("H10#0")[0], 2) is False

    single = solve(cards("S2#0"), 2)
    assert single.kind == KIND_SINGLE and single.key_rank == LEVEL_POWER
    assert single.natural_rank == 15

    pair = solve(cards("S2#0", "H2#0"), 2)
    assert pair.kind == KIND_PAIR and pair.key_rank == LEVEL_POWER
    assert pair.wild_count == 1

    triple = solve(cards("C7#0", "C7#1", "H2#0"), 2)
    assert triple.kind == KIND_TRIPLE and triple.natural_rank == 7
    assert triple.wild_count == 1

    # 枚举也必须用到这个逢人配：两张 7 + 红桃 2 是一组三同张 7
    leads = enumerateLeads(cards("C7#0", "C7#1", "H2#0", "S3#0"), 2)
    assert any(
        option["pattern"].kind == KIND_TRIPLE and option["pattern"].natural_rank == 7
        for option in leads
    )


def test_triple_with_one_is_not_a_valid_pattern() -> None:
    # 2026-12-20：掼蛋取消三带一；三带二仍只比三张点数
    assert solve(cards("S7#0", "H7#0", "C7#0", "D3#0"), LEVEL) is None
    # 候选枚举也不再把「三张 + 任意一张」当领出牌型
    leads = enumerateLeads(cards("S7#0", "H7#0", "C7#0", "D3#0"), LEVEL)
    assert all(len(option["cards"]) != 4 for option in leads)
    two = solve(cards("S7#0", "H7#0", "C7#0", "S3#0", "H3#0"), LEVEL)
    assert two.kind == KIND_TRIPLE_PAIR and two.natural_rank == 7 and two.extra_rank == 3


def test_triple_with_pair_rejects_two_different_kickers() -> None:
    # 三带二必须带一对：S3 + H4 不成对（07 §3.10）
    assert solve(cards("S7#0", "H7#0", "C7#0", "S3#0", "H4#0"), LEVEL) is None


def test_four_with_two_allows_any_two_kickers() -> None:
    pattern = solve(
        cards("S7#0", "S7#1", "H7#0", "C7#0", "S3#0", "H4#0"), LEVEL
    )
    assert pattern.kind == KIND_FOUR_TWO and pattern.natural_rank == 7


def test_straight_needs_five_cards() -> None:
    # 金用例 36、37：45678 与 78910J 合法
    assert solve(cards("S4#0", "H5#0", "C6#0", "D7#0", "S8#0"), LEVEL).kind == KIND_STRAIGHT
    assert solve(cards("S7#0", "H8#0", "C9#0", "D10#0", "SJ#0"), LEVEL).kind == KIND_STRAIGHT
    # 金用例 38：4 张顺子被拒
    assert solve(cards("SA#0", "H2#0", "C3#0", "D4#0"), LEVEL) is None


def test_straight_ace_at_both_ends() -> None:
    low = solve(cards("SA#0", "H2#0", "C3#0", "D4#0", "S5#0"), LEVEL)
    assert low.kind == KIND_STRAIGHT and low.key_rank == 5  # A2345 最小
    high = solve(cards("S10#0", "HJ#0", "CQ#0", "DK#0", "SA#0"), LEVEL)
    assert high.kind == KIND_STRAIGHT and high.key_rank == 14  # 10JQKA 最大


def test_straight_flush_is_exactly_five_cards() -> None:
    flush = solve(cards("S3#0", "S4#0", "S5#0", "S6#0", "S7#0"), LEVEL)
    assert flush.kind == KIND_STRAIGHT_FLUSH and flush.count == 5
    assert flush.flush_suit == "S"
    # 竞技规则：顺子/同花顺只能恰好 5 张，6 张连续单张不成立
    assert solve(cards("S3#0", "S4#0", "S5#0", "S6#0", "S7#0", "S8#0"), LEVEL) is None
    assert solve(cards("S3#0", "H4#0", "C5#0", "D6#0", "S7#0", "H8#0"), LEVEL) is None


def test_consecutive_pairs_and_steel_plate_are_fixed_length() -> None:
    pairs = solve(cards("S3#0", "H3#0", "S4#0", "H4#0", "S5#0", "H5#0"), LEVEL)
    assert pairs.kind == KIND_CONSECUTIVE_PAIRS and pairs.count == 6
    assert pairs.key_rank == 5
    plate = solve(
        cards("S3#0", "H3#0", "C3#0", "S4#0", "H4#0", "C4#0"), LEVEL
    )
    assert plate.kind == KIND_STEEL_PLATE and plate.count == 6


def test_consecutive_pairs_lowest_is_a23() -> None:
    pattern = solve(cards("SA#0", "HA#0", "S2#0", "H2#0", "S3#0", "H3#0"), LEVEL)
    assert pattern.kind == KIND_CONSECUTIVE_PAIRS and pattern.key_rank == 3


def test_bombs_and_joker_bomb() -> None:
    bomb = solve(cards("S7#0", "H7#0", "C7#0", "D7#0"), LEVEL)
    assert bomb.kind == KIND_BOMB and bomb.count == 4
    joker = solve(
        cards("JOKER_BIG#0", "JOKER_BIG#1", "JOKER_SMALL#0", "JOKER_SMALL#1"), LEVEL
    )
    assert joker.kind == KIND_JOKER_BOMB


@pytest.mark.parametrize(
    "ids",
    [
        ("S7#0", "S7#1", "H7#0", "C7#0", "D7#0"),
        ("S6#0", "S6#1", "H6#0", "C6#0", "D6#0", "S10#0"),
    ],
)
def test_only_same_rank_is_bomb(ids) -> None:
    pattern = solve(cards(*ids), LEVEL)
    if len(ids) == 5:
        assert pattern.kind == KIND_BOMB and pattern.count == 5
    else:
        # 5 张 6 + 1 张 10：不是炸弹，也不是四带二（四带二只要 4 张同点）
        assert pattern is None


def test_level_card_counts_as_natural_in_sequence() -> None:
    # 07 §3.2：打 10 时 9-10-J-Q-K 仍是顺子（级牌在序列里按原点数）
    pattern = solve(cards("S9#0", "C10#0", "DJ#0", "HQ#0", "SK#0"), LEVEL)
    assert pattern.kind == KIND_STRAIGHT and pattern.key_rank == 13


def test_enumerate_leads_expands_every_straight_combination() -> None:
    """重复点数的每条花色组合都是独立候选，前端整理态才能逐条切换出牌。"""
    hand = cards(
        "H3#0", "D3#0", "S4#0", "H4#0", "D5#0", "H6#0", "S7#0", "D7#0"
    )
    leads = enumerateLeads(hand, LEVEL)
    combos = set()
    for item in leads:
        pattern = item["pattern"]
        if (
            pattern.kind == KIND_STRAIGHT
            and pattern.sequence
            and pattern.sequence[0] == 3
            and pattern.count == 5
        ):
            combos.add(frozenset(card.id for card in item["cards"]))
    # 3 有 2 张、4 有 2 张、7 有 2 张 → 2×2×1×1×2 = 8 条
    assert len(combos) == 8
    assert all(len(combo) == 5 for combo in combos)
