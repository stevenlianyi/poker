"""升级(双扣) 一轮胜负比较（07 §1.5 末段、§1.6 盖毙；07 §5.4 用例 30、31）。

- 只有同组跟牌或毙牌能赢，垫牌一律不参与；
- 结构不足（对子数少于领出）的一手视为最小，压不过结构达标的一手；
- 同型同点时先出者为大（`beats` 只在严格更大时返回 True）。
"""

from __future__ import annotations

from game.families.shuangkou.patterns import patternOf
from game.families.shuangkou.trick import beats, playView, trickWinner
from tests.game.shuangkouFixture import cards, trumpOf


def _hand(cardList, trump) -> dict:
    return {"cards": cardList, "pattern": patternOf(cardList, trump)}


# ---------------------------------------------------------------- 同组比大小


def test_bigger_pair_wins():
    trump = trumpOf(2, "H")
    lead = _hand(cards("S6#0", "S6#1"), trump)
    small = _hand(cards("SK#0", "SK#1"), trump)
    big = _hand(cards("SA#0", "SA#1"), trump)
    assert beats(big, small, lead, trump) is True
    assert beats(small, big, lead, trump) is False


def test_same_rank_earlier_play_wins():
    """同型同点先出为大：后来的同点牌不能反超（07 §1.5 末段）。"""
    trump = trumpOf(2, "H")
    lead = _hand(cards("SA#0"), trump)
    follow = _hand(cards("SA#1"), trump)
    assert beats(follow, lead, lead, trump) is False


def test_off_suit_discard_never_wins():
    """打 7 无主：♠A 与 ♥A 同为 A，但 ♥A 是垫牌，先出的 ♠A 大（07 §5.4 用例 30）。"""
    trump = trumpOf(7, None)
    lead = _hand(cards("SA#0"), trump)
    discard = _hand(cards("HA#0"), trump)
    assert beats(discard, lead, lead, trump) is False


def test_pair_beats_pairless_follow():
    """领对子、跟家无对只能出两张单牌（视为最小），真对子必须压过它（07 §1.6 第 2 条）。"""
    trump = trumpOf(2, "H")
    lead = _hand(cards("S6#0", "S6#1"), trump)
    pairless = _hand(cards("SA#0", "SK#0"), trump)
    pair = _hand(cards("SQ#0", "SQ#1"), trump)
    assert beats(pair, pairless, lead, trump) is True
    assert beats(pairless, pair, lead, trump) is False


def test_structure_short_cannot_win():
    """领 2 对，跟家 4 张全单 → 对子数不足，即使点数更大也不能赢。"""
    trump = trumpOf(7, "S")
    lead = _hand(cards("S7#0", "S7#1", "H7#0", "H7#1"), trump)
    loose = _hand(cards("SA#0", "SK#0", "SQ#0", "SJ#0"), trump)
    strong = _hand(cards("S3#0", "S3#1", "S4#0", "S4#1"), trump)
    assert beats(loose, strong, lead, trump) is False


# ---------------------------------------------------------------- 毙牌


def test_ruff_beats_same_suit_follow():
    trump = trumpOf(2, "S")
    lead = _hand(cards("H6#0", "H6#1"), trump)
    follow = _hand(cards("HA#0", "HA#1"), trump)
    ruff = _hand(cards("S3#0", "S3#1"), trump)
    assert beats(ruff, follow, lead, trump) is True
    assert beats(follow, ruff, lead, trump) is False


def test_lower_ruff_loses_to_higher_ruff():
    trump = trumpOf(2, "S")
    lead = _hand(cards("H6#0", "H6#1"), trump)
    low = _hand(cards("S3#0", "S3#1"), trump)
    high = _hand(cards("S9#0", "S9#1"), trump)
    assert beats(high, low, lead, trump) is True
    assert beats(low, high, lead, trump) is False


def test_no_trump_only_joker_ruff_wins():
    """打 7 无主：一对大王毙一对小王（07 §5.4 用例 31，王仍按级别排序）。"""
    trump = trumpOf(7, None)
    lead = _hand(cards("JOKER_SMALL#0", "JOKER_SMALL#1"), trump)
    big = _hand(cards("JOKER_BIG#0", "JOKER_BIG#1"), trump)
    assert beats(big, lead, lead, trump) is True
    assert beats(lead, big, lead, trump) is False


def test_trump_follow_beats_plain_follow():
    """领主牌时，主牌跟牌互相比；副牌垫牌不参与。"""
    trump = trumpOf(7, "S")
    lead = _hand(cards("S3#0"), trump)
    trumpFollow = _hand(cards("S5#0"), trump)
    plain = _hand(cards("HA#0"), trump)
    assert beats(trumpFollow, lead, lead, trump) is True
    assert beats(plain, lead, lead, trump) is False


# ---------------------------------------------------------------- 一轮定赢家


def test_trick_winner_keeps_first_when_tied():
    trump = trumpOf(2, "H")
    lead = _hand(cards("S6#0"), trump)
    plays = [
        _hand(cards("SA#0"), trump),
        _hand(cards("SA#1"), trump),
        _hand(cards("SK#0"), trump),
        _hand(cards("S3#0"), trump),
    ]
    assert trickWinner(lead, plays, trump) == 0


def test_trick_winner_picks_ruff():
    trump = trumpOf(2, "S")
    lead = _hand(cards("H6#0", "H6#1"), trump)
    plays = [
        _hand(cards("HA#0", "HA#1"), trump),
        _hand(cards("H9#0", "H9#1"), trump),
        _hand(cards("S4#0", "S4#1"), trump),
        _hand(cards("D3#0", "D4#0"), trump),
    ]
    assert trickWinner(lead, plays, trump) == 2


def test_play_view_reports_structure():
    trump = trumpOf(7, "S")
    view = playView(cards("S7#0", "S7#1", "H7#0", "H7#1"), trump)
    assert view["kind"] == "tractor"
    assert view["count"] == 4
    assert view["pairs"] == 2
    assert view["is_bomb"] is False
