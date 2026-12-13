"""掼蛋的逢人配求解（07 §3.5；金用例 11、12）。

覆盖：补顺子/同花顺/对子/炸弹、多解取最大、三带二按更大者作三张、
不可代王、不可拼天王炸、`declaredWild` 记录所代牌。
"""

from __future__ import annotations

from game.families.guandan.compare import beats
from game.families.guandan.patterns import (
    KIND_BOMB,
    KIND_PAIR,
    KIND_STRAIGHT,
    KIND_STRAIGHT_FLUSH,
    KIND_TRIPLE_PAIR,
)
from game.families.guandan.wild import declaredText, solve
from tests.game.guandanFixture import cards

LEVEL = 10


def test_golden_11_two_three_four_wild_six_is_straight() -> None:
    """打 10：`2,3,4,♥10,6` 可组 23456 顺子（红桃 10 代 5）。"""
    pattern = solve(cards("S2#0", "S3#0", "S4#0", "H10#0", "S6#0"), LEVEL)
    assert pattern.kind in (KIND_STRAIGHT, KIND_STRAIGHT_FLUSH)
    assert pattern.count == 5
    assert list(pattern.sequence) == [15, 3, 4, 5, 6]  # 2,3,4,5,6
    assert pattern.declared and pattern.declared[0]["as_rank"] == 5
    assert "作" in declaredText(pattern.declared)


def test_golden_12_four_sixes_with_two_wilds_is_six_bomb() -> None:
    """4 张 6 + 2 张红桃级牌 = 6 张炸，可压同花顺。"""
    pattern = solve(
        cards("S6#0", "S6#1", "H6#0", "C6#0", "H10#0", "H10#1"), LEVEL
    )
    assert pattern.kind == KIND_BOMB and pattern.count == 6
    assert [item["as_rank"] for item in pattern.declared] == [6, 6]
    flush = solve(cards("S3#0", "S4#0", "S5#0", "S6#0", "S7#0"), LEVEL)
    assert beats(pattern, flush) is True
    assert beats(flush, pattern) is False


def test_wild_can_complete_straight_flush_as_needed_suit() -> None:
    pattern = solve(cards("S3#0", "S4#0", "S5#0", "S6#0", "H10#0"), LEVEL)
    assert pattern.kind == KIND_STRAIGHT_FLUSH
    assert pattern.flush_suit == "S"
    assert pattern.declared[0]["as_rank"] == 7
    assert pattern.declared[0]["as_suit"] == "S"


def test_multi_solution_picks_largest() -> None:
    """6、7、8 + 两张配牌：可成 45678 / 56789 / 6789 10，取最大（至 10）。"""
    pattern = solve(cards("S6#0", "H7#0", "C8#0", "H10#0", "H10#1"), LEVEL)
    assert pattern.kind in (KIND_STRAIGHT, KIND_STRAIGHT_FLUSH)
    assert pattern.key_rank == 10
    assert sorted(item["as_rank"] for item in pattern.declared) == [9, 10]


def test_wild_pair_and_triple() -> None:
    pair = solve(cards("S8#0", "H10#0"), LEVEL)
    assert pair.kind == KIND_PAIR and pair.natural_rank == 8
    twoWilds = solve(cards("H10#0", "H10#1"), LEVEL)
    assert twoWilds.kind == KIND_PAIR and twoWilds.natural_rank == LEVEL


def test_triple_with_pair_takes_bigger_triple() -> None:
    """补三带二按更大者（作三张）：5,5,7,7 + 配牌 → 777 + 55。"""
    pattern = solve(cards("S5#0", "H5#0", "S7#0", "H7#0", "H10#0"), LEVEL)
    assert pattern.kind == KIND_TRIPLE_PAIR
    assert pattern.natural_rank == 7
    assert pattern.extra_rank == 5


def test_wild_cannot_replace_joker() -> None:
    assert solve(cards("JOKER_BIG#0", "H10#0"), LEVEL) is None
    assert solve(cards("JOKER_BIG#0", "JOKER_SMALL#0", "H10#0"), LEVEL) is None


def test_wild_cannot_form_joker_bomb() -> None:
    # 3 张王 + 1 张配牌：不是天王炸（07 §3.10）
    assert solve(
        cards("JOKER_BIG#0", "JOKER_BIG#1", "JOKER_SMALL#0", "H10#0"), LEVEL
    ) is None
    # 2 大 2 小才是天王炸，且不允许配牌参与
    pattern = solve(
        cards("JOKER_BIG#0", "JOKER_BIG#1", "JOKER_SMALL#0", "JOKER_SMALL#1"), LEVEL
    )
    assert pattern.kind == "joker_bomb"
    assert pattern.declared == ()


def test_wild_as_itself_is_level_card() -> None:
    single = solve(cards("H10#0"), LEVEL)
    assert single.kind == "single" and single.key_rank == 15  # 级牌档位最高于 A
    assert single.declared == ()


def test_red_ten_alone_pair_with_level_card() -> None:
    pattern = solve(cards("S10#0", "H10#0"), LEVEL)
    assert pattern.kind == KIND_PAIR and pattern.natural_rank == LEVEL
