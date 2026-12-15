"""升级(双扣) 级牌与主牌序（07 §1.2、§1.5；07 §5.4 用例 1、1b、28–33）。

覆盖：

- 「级牌不入副牌连对」：有主局与无主局的 `♠7♠7 + ♠8♠8` 都不是拖拉机（用例 1、1b）；
- 主序相邻的不同级可连对：`♠7♠7 + ♥7♥7`、`小王小王 + ♠7♠7 + ♥7♥7`（用例 32、33）；
- 无主局主牌 = 王 + 级牌（`6N` 张）、四色级牌同为主牌同档、`♠A` 无主花色加成、王对压王对（用例 28–31）。
"""

from __future__ import annotations

from game.families.shuangkou.patterns import PATTERN_PAIR, PATTERN_TRACTOR, patternOf
from game.families.shuangkou.trick import beats, trickWinner
from game.families.shuangkou.trump import GROUP_TRUMP, levelRank
from tests.game.shuangkouFixture import cards, deckCards, trumpOf

# ---------------------------------------------------------------- 级牌与主牌


def test_level_rank_maps_two_to_fifteen():
    """级别号 2 用 rank 15 表示，其余级别号与 rank 相同（07 §0.1）。"""
    assert levelRank(2) == 15
    assert [levelRank(value) for value in (3, 10, 11, 12, 13, 14)] == [3, 10, 11, 12, 13, 14]


def test_main_level_beats_off_level_beats_main_ace():
    """主级牌 > 副级牌 > 主花色 A（07 §1.2 有主局牌点序）。"""
    trump = trumpOf(7, "S")
    mainLevel = cards("S7#0")[0]
    offLevel = cards("H7#0")[0]
    mainAce = cards("SA#0")[0]
    offAce = cards("HA#0")[0]
    assert trump.power(mainLevel) > trump.power(offLevel) > trump.power(mainAce)
    assert trump.power(mainAce) > trump.power(offAce)
    # 主花色 2 仍然大于副牌 A（07 §1.2「♠2 > 副牌A」）
    assert trump.power(cards("S2#0")[0]) > trump.power(offAce)


def test_jokers_are_top_and_do_not_connect_to_ace():
    """大王 > 小王 > 主级牌；王没有点数，不与 A 连（07 §1.5 表第 5 行）。"""
    trump = trumpOf(7, "S")
    assert trump.power(cards("JOKER_BIG#0")[0]) > trump.power(cards("JOKER_SMALL#0")[0])
    assert trump.power(cards("JOKER_SMALL#0")[0]) > trump.power(cards("S7#0")[0])
    # ♠A♠A + 小王小王 不是拖拉机
    combo = cards("SA#0", "SA#1", "JOKER_SMALL#0", "JOKER_SMALL#1")
    assert patternOf(combo, trump).kind != PATTERN_TRACTOR


def test_level_card_is_pulled_out_of_its_suit():
    """有主局级牌被抽到主牌区：♠7♠7 + ♠8♠8 不构成拖拉机（07 §5.4 用例 1）。"""
    trump = trumpOf(7, "S")
    hand = cards("S7#0", "S7#1", "S8#0", "S8#1")
    assert patternOf(hand, trump).kind != PATTERN_TRACTOR
    # 抽走 7 之后，主花色里 6 与 8 变成相邻档位（同一套阶梯的自然结果）
    neighbors = cards("S6#0", "S6#1", "S8#0", "S8#1")
    assert patternOf(neighbors, trump).kind == PATTERN_TRACTOR


def test_no_trump_level_card_is_trump():
    """无主局级牌仍是主牌：♠7♠7 + ♠8♠8 不构成拖拉机（07 §5.4 用例 1b，2026-12-15 修订）。"""
    trump = trumpOf(7, None)
    hand = cards("S7#0", "S7#1", "S8#0", "S8#1")
    assert patternOf(hand, trump).kind != PATTERN_TRACTOR
    # 级牌从副牌阶梯抽走：♠8♠8 + ♠9♠9 相邻，仍可连对
    neighbors = cards("S8#0", "S8#1", "S9#0", "S9#1")
    assert patternOf(neighbors, trump).kind == PATTERN_TRACTOR
    # 四色级牌同为主牌同档，♠7 与 ♥7 等价，且都在副牌 A 之上
    spadeSeven = cards("S7#0")[0]
    heartSeven = cards("H7#0")[0]
    assert trump.isTrump(spadeSeven) and trump.isTrump(heartSeven)
    assert trump.index(spadeSeven) == trump.index(heartSeven)
    assert trump.group(spadeSeven) == GROUP_TRUMP and trump.group(heartSeven) == GROUP_TRUMP
    assert trump.power(spadeSeven) == trump.power(heartSeven)
    assert trump.power(spadeSeven) > trump.power(cards("SA#0")[0])


def test_no_trump_trumps_are_jokers_and_level_cards():
    """无主局主牌 = 2N 张王 + 4N 张级牌，且不存在主花色牌（07 §1.2、§5.3 校验清单）。"""
    trump = trumpOf(7, None, decks=2)
    deck = deckCards(2)
    trumps = [card for card in deck if trump.isTrump(card)]
    assert len(trumps) == 12
    assert sum(1 for card in trumps if card.isJoker) == 4
    assert sum(1 for card in trumps if not card.isJoker and card.rank == levelRank(7)) == 8
    assert all(card.isJoker or card.rank == levelRank(7) for card in trumps)
    assert trump.trumpCount() == 12
    # 无主局不存在主花色牌：非级牌的 ♠8 仍是副牌
    assert not trump.isTrump(cards("S8#0")[0])


def test_no_trump_level_two_cards_are_trump():
    """打 2 无主：四色 2 都是主牌，排在副牌 A 之上（Steven 2026-12-15 定稿）。"""
    trump = trumpOf(2, None)
    for cardID in ("S2#0", "H2#0", "C2#0", "D2#0"):
        assert trump.isTrump(cards(cardID)[0])
    for cardID in ("S2#0", "H2#0", "C2#0", "D2#0"):
        assert trump.power(cards(cardID)[0]) > trump.power(cards("SA#0")[0])


def test_no_trump_same_rank_tie_goes_to_first_player():
    """无主局 ♠A 与 ♥A 同为 A：先出者大（07 §5.4 用例 30）。"""
    trump = trumpOf(7, None)
    lead = {"cards": cards("SA#0"), "pattern": patternOf(cards("SA#0"), trump)}
    follow = {"cards": cards("HA#0"), "pattern": patternOf(cards("HA#0"), trump)}
    assert beats(follow, lead, lead, trump) is False
    plays = [{"seat": 0, **lead}, {"seat": 1, **follow}]
    assert trickWinner(lead, plays, trump) == 0


def test_no_trump_pair_of_big_jokers_beats_small_jokers():
    """无主局一对小王 vs 一对大王：大王对大（07 §5.4 用例 31）。"""
    trump = trumpOf(7, None)
    small = cards("JOKER_SMALL#0", "JOKER_SMALL#1")
    big = cards("JOKER_BIG#0", "JOKER_BIG#1")
    lead = {"cards": small, "pattern": patternOf(small, trump)}
    follow = {"cards": big, "pattern": patternOf(big, trump)}
    assert lead["pattern"].kind == PATTERN_PAIR
    assert beats(follow, lead, lead, trump) is True
    plays = [{"seat": 0, **lead}, {"seat": 1, **follow}]
    assert trickWinner(lead, plays, trump) == 1


def test_no_trump_joker_pair_is_a_tractor_with_small_joker():
    """无主局主牌序相邻可连对：一对大王 + 一对小王（07 §1.5 表第 1 行）。"""
    trump = trumpOf(7, None)
    combo = cards("JOKER_BIG#0", "JOKER_BIG#1", "JOKER_SMALL#0", "JOKER_SMALL#1")
    pattern = patternOf(combo, trump)
    assert pattern.kind == PATTERN_TRACTOR
    assert pattern.group == GROUP_TRUMP
    assert pattern.pairs == 2


def test_trump_tractor_with_main_and_off_level_pair():
    """主序相邻的不同级可连对：♠7♠7 + ♥7♥7 是 4 张拖拉机（07 §5.4 用例 32）。"""
    trump = trumpOf(7, "S")
    combo = cards("S7#0", "S7#1", "H7#0", "H7#1")
    pattern = patternOf(combo, trump)
    assert pattern.kind == PATTERN_TRACTOR
    assert pattern.count == 4
    assert pattern.pairs == 2


def test_trump_tractor_small_joker_plus_level_pairs():
    """小王小王 + ♠7♠7 + ♥7♥7 是 6 张三连对（07 §5.4 用例 33）。"""
    trump = trumpOf(7, "S")
    combo = cards("JOKER_SMALL#0", "JOKER_SMALL#1", "S7#0", "S7#1", "H7#0", "H7#1")
    pattern = patternOf(combo, trump)
    assert pattern.kind == PATTERN_TRACTOR
    assert pattern.count == 6
    assert pattern.pairs == 3


def test_off_level_pair_connects_to_main_level_but_not_to_off_ace():
    """副级牌属主牌：与主级牌相连，但不与副牌 A 连（07 §1.2、§1.5）。"""
    trump = trumpOf(7, "S")
    connected = cards("H7#0", "H7#1", "S7#0", "S7#1")
    assert patternOf(connected, trump).kind == PATTERN_TRACTOR
    broken = cards("HA#0", "HA#1", "H7#0", "H7#1")
    # ♥A 是副牌、♥7 是主牌，跨组不能连对
    assert patternOf(broken, trump).kind != PATTERN_TRACTOR


def test_no_trump_small_joker_pair_connects_to_level_pair():
    """无主局主牌序：级牌对(98) 与小王对(99) 相邻，可组成 4 张拖拉机。"""
    trump = trumpOf(7, None)
    combo = cards("JOKER_SMALL#0", "JOKER_SMALL#1", "S7#0", "S7#1")
    pattern = patternOf(combo, trump)
    assert pattern.kind == PATTERN_TRACTOR
    assert pattern.group == GROUP_TRUMP
    assert pattern.pairs == 2
