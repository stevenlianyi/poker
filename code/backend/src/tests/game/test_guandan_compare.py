"""掼蛋的炸弹层级与压制（07 §3.4；金用例 13、39）。

```
4 张炸 < 5 张炸 < 同花顺 < 6 张炸 < 7 张炸 < 8 张炸 < 天王炸
```
"""

from __future__ import annotations

import pytest

from game.families.guandan.compare import TIER_JOKER_BOMB, TIER_NORMAL, beats, tierOf
from game.families.guandan.wild import solve
from tests.game.guandanFixture import cards

LEVEL = 10


def _bomb(size: int, rank: str = "6"):
    """造 `size` 张同点炸弹（超过 4 张的部分用红桃级牌补，最多补 2 张）。"""
    pool = [
        f"S{rank}#0",
        f"S{rank}#1",
        f"H{rank}#0",
        f"H{rank}#1",
        f"C{rank}#0",
        f"C{rank}#1",
        f"D{rank}#0",
        f"D{rank}#1",
    ]
    wilds = ["H10#0", "H10#1"]
    wildCount = min(2, max(0, size - 4))
    assert size - wildCount >= 4
    return solve(cards(*pool[: size - wildCount], *wilds[:wildCount]), LEVEL)


def test_bomb_ladder_order() -> None:
    b4 = _bomb(4)
    b5 = _bomb(5)
    b6 = _bomb(6)
    b7 = _bomb(7)
    b8 = _bomb(8)
    flush = solve(cards("S3#0", "S4#0", "S5#0", "S6#0", "S7#0"), LEVEL)
    joker = solve(
        cards("JOKER_BIG#0", "JOKER_BIG#1", "JOKER_SMALL#0", "JOKER_SMALL#1"), LEVEL
    )
    ladder = [b4, b5, flush, b6, b7, b8, joker]
    for lower, higher in zip(ladder, ladder[1:]):
        assert beats(higher, lower) is True, f"{higher.kind}{higher.count} 应压 {lower.kind}{lower.count}"
        assert beats(lower, higher) is False
    assert tierOf(joker) == TIER_JOKER_BOMB


def test_golden_13_straight_flush_beats_five_bomb() -> None:
    flush = solve(cards("S3#0", "S4#0", "S5#0", "S6#0", "S7#0"), LEVEL)
    bomb5 = _bomb(5)
    assert bomb5.kind == "bomb" and bomb5.count == 5
    assert beats(flush, bomb5) is True
    assert beats(bomb5, flush) is False


def test_straight_flush_cannot_beat_six_bomb() -> None:
    flush = solve(cards("S3#0", "S4#0", "S5#0", "S6#0", "S7#0"), LEVEL)
    bomb6 = _bomb(6)
    assert beats(flush, bomb6) is False
    assert beats(bomb6, flush) is True


def test_bomb_beats_any_normal_pattern() -> None:
    bomb4 = _bomb(4)
    pair = solve(cards("SA#0", "HA#0"), LEVEL)
    straight = solve(cards("S3#0", "H4#0", "C5#0", "D6#0", "S7#0"), LEVEL)
    assert tierOf(pair) == TIER_NORMAL
    assert beats(bomb4, pair) is True
    assert beats(bomb4, straight) is True


def test_golden_39_straight_of_different_lengths_not_comparable() -> None:
    five = solve(cards("S7#0", "H8#0", "C9#0", "D10#0", "SJ#0"), LEVEL)
    six = solve(cards("S4#0", "H5#0", "C6#0", "D7#0", "S8#0", "H9#0"), LEVEL)
    assert five.kind == six.kind == "straight"
    assert (five.count, six.count) == (5, 6)
    assert beats(six, five) is False
    assert beats(five, six) is False


def test_same_point_first_play_wins() -> None:
    pair = solve(cards("S7#0", "H7#0"), LEVEL)
    assert beats(pair, pair) is False


@pytest.mark.parametrize(
    "left,right",
    [
        ("S7#0", "S8#0"),
    ],
)
def test_single_compare_by_power_rank(left, right) -> None:
    low = solve(cards(left), LEVEL)
    high = solve(cards(right), LEVEL)
    assert beats(high, low) is True


def test_level_card_outranks_ace() -> None:
    level = solve(cards("S10#0"), LEVEL)
    ace = solve(cards("SA#0"), LEVEL)
    assert beats(level, ace) is True
    assert beats(ace, level) is False


def test_joker_order() -> None:
    big = solve(cards("JOKER_BIG#0"), LEVEL)
    small = solve(cards("JOKER_SMALL#0"), LEVEL)
    levelCard = solve(cards("S10#0"), LEVEL)
    assert beats(big, small) is True
    assert beats(small, levelCard) is True
    assert beats(levelCard, small) is False
