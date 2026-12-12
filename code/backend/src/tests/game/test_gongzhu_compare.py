"""拱猪比大小金用例（07 §5.4 的 9i、9j、9k、9l 与 07 §2.6 定稿口径）。

07 §2.6 定稿：`♦ 对子 > 任意两非对 > ♠/♥/♣ 对子`；对子之间只比点数、不看花色；
非对之间比两张中较大的一张；垫牌（缺门）恒为最小。
"""

from __future__ import annotations

from game.families.gongzhu.compare import comparePlays, playKind, trickWinner
from tests.game.gongzhuFixture import cards


def test_case9i_diamond_pair_beats_non_pair() -> None:
    """9i：♦K♦K 对子 vs ♠A♠2 两非对 → 方片对子最大，♦KK 赢。"""
    diamondPair = cards("DK#0", "DK#1")
    spadeNonPair = cards("SA#0", "S2#0")
    assert playKind(diamondPair) == "pair"
    assert playKind(spadeNonPair) == "non_pair"
    assert comparePlays(diamondPair, spadeNonPair) > 0


def test_case9j_other_pair_loses_to_non_pair() -> None:
    """9j：♠A♠A 对子 vs 两非对 → 黑桃对子最小，两非对赢（对子垫底）。"""
    spadePair = cards("SA#0", "SA#1")
    nonPair = cards("D2#0", "H3#0")
    assert playKind(spadePair) == "pair"
    assert comparePlays(spadePair, nonPair) < 0


def test_case9k_pairs_compare_by_rank_only() -> None:
    """9k：♠KK 对子 vs ♥QQ 对子 → ♠KK 赢（对子间只比点数，不分花色）。"""
    spadeKings = cards("SK#0", "SK#1")
    heartQueens = cards("HQ#0", "HQ#1")
    assert comparePlays(spadeKings, heartQueens) > 0
    assert comparePlays(heartQueens, spadeKings) < 0


def test_case9l_diamond_pair_beats_other_pair_regardless_of_rank() -> None:
    """9l：♦2♦2 对子 vs ♠A♠A 对子 → ♦22 赢（方片对子压其余花色对子，不看点数）。"""
    diamondTwos = cards("D2#0", "D2#1")
    spadeAces = cards("SA#0", "SA#1")
    assert comparePlays(diamondTwos, spadeAces) > 0


def test_single_compare_by_point() -> None:
    """单张按点数：A > K > … > 2，同点先出为大（`comparePlays` 返回 0）。"""
    ace = cards("SA#0")
    king = cards("SK#0")
    two = cards("S2#0")
    assert comparePlays(ace, king) > 0
    assert comparePlays(king, two) > 0
    assert comparePlays(cards("SA#0"), cards("HA#0")) == 0


def test_non_pair_compares_higher_card() -> None:
    """两非对比两张中较大的一张：A2 > KQ；同大再比第二张：A3 > A2。"""
    assert comparePlays(cards("SA#0", "S2#0"), cards("SK#0", "SQ#0")) > 0
    assert comparePlays(cards("SA#0", "S3#0"), cards("SA#1", "S2#0")) > 0


def test_trick_winner_follows_suit_gate() -> None:
    """实盘收口额外要求跟出领出花色：缺门垫牌恒为最小（07 §2.6「垫牌」行）。"""
    leadSuit = "S"
    plays = [
        cards("SK#0", "SK#1"),      # 领出 ♠KK
        cards("D2#0", "H3#0"),      # 缺门垫牌 → 最小
        cards("SA#0", "S2#0"),      # 跟 ♠ 两非对 → 管住非方片对子
        cards("S5#0", "S4#0"),
    ]
    assert trickWinner(leadSuit, plays) == 2


def test_trick_winner_diamond_pair_wins_when_led() -> None:
    """领 ♦KK 时，缺门的 ♠A♠2 是垫牌，♦KK 收分（07 §5.4 9i 的实盘形态）。"""
    plays = [cards("DK#0", "DK#1"), cards("SA#0", "S2#0")]
    assert trickWinner("D", plays) == 0


def test_trick_winner_first_player_wins_tie() -> None:
    """同强度时先出者大（07 §2.6「同级先出为大」）。"""
    plays = [cards("S9#0"), cards("S9#1")]
    assert trickWinner("S", plays) == 0
