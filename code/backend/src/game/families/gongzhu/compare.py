"""拱猪 比大小（07 §2.6）。

单张：按点数（`2` 最小，07 §0.1 的 rank 15 走 `orderRank` 折算成 2）。

两副牌的三种出牌形态与强度（07 §2.6 定稿）：

```
♦ 对子  >  任意两非对  >  ♠/♥/♣ 对子
```

- 对子 = **同花色 + 同点数**的两张（两副牌才有）；
- 对子之间**只比点数、不看花色**（`♠KK > ♥QQ`）；
- 非对之间比**两张中较大的一张**（`A2 > KQ`），同大再比第二张；
- 垫牌（缺门、不含领出花色）恒为最小，永远不参与比大小。

`comparePlays()` 是**纯牌型比较**（不看领出花色），供 07 §5.4 的金用例直接断言；
实盘收口走 `trickWinner()`，它额外要求「跟出领出花色」才能赢（07 §2.6
「无该花色则垫牌」「垫牌恒为最小」）。
"""

from __future__ import annotations

from game.cards import SUIT_DIAMOND, orderRank

__all__ = [
    "CATEGORY_DISCARD",
    "CATEGORY_NON_PAIR",
    "CATEGORY_PAIR",
    "CATEGORY_PAIR_DIAMOND",
    "comparePlays",
    "followsSuit",
    "isPair",
    "pairOf",
    "playKind",
    "strength",
    "trickStrength",
    "trickWinner",
]

# 牌型强度（07 §2.6「花色顺序」）：垫牌 < 其余花色对子 < 两非对 < 方片对子
CATEGORY_DISCARD = 0
CATEGORY_PAIR = 1
CATEGORY_NON_PAIR = 2
CATEGORY_PAIR_DIAMOND = 3


def isPair(cards) -> bool:
    """对子 = 同花色 + 同点数的两张（07 §2.6，两副牌才有）。"""
    items = list(cards or ())
    if len(items) != 2:
        return False
    return items[0].suit == items[1].suit and int(items[0].rank) == int(items[1].rank)


def pairOf(cards) -> tuple[str, int] | None:
    """对子的 `(花色, 点数)`；不是对子返回 None。"""
    items = list(cards or ())
    return (items[0].suit, int(items[0].rank)) if isPair(items) else None


def playKind(cards) -> str:
    """`single` / `pair` / `non_pair`（两张但不是对子）。"""
    items = list(cards or ())
    if len(items) == 1:
        return "single"
    if len(items) == 2:
        return "pair" if isPair(items) else "non_pair"
    return "invalid"


def followsSuit(cards, suit: str) -> bool:
    """整手牌是否都属于领出花色（缺门垫牌为 False）。"""
    return all(card.suit == suit for card in cards or ())


def strength(cards) -> tuple:
    """纯牌型强度（不看领出花色）：金用例与 `comparePlays` 用。"""
    kind = playKind(cards)
    items = list(cards or ())
    if kind == "single":
        return (CATEGORY_NON_PAIR, orderRank(items[0].rank))
    if kind == "pair":
        rank = orderRank(items[0].rank)
        category = CATEGORY_PAIR_DIAMOND if items[0].suit == SUIT_DIAMOND else CATEGORY_PAIR
        return (category, rank)
    if kind == "non_pair":
        return (CATEGORY_NON_PAIR, *sorted((orderRank(card.rank) for card in items), reverse=True))
    return (CATEGORY_DISCARD,)


def comparePlays(left, right) -> int:
    """纯牌型比较：`left` 大返回 1，小返回 -1，完全同强返回 0（同级先出为大）。"""
    leftKey = strength(left)
    rightKey = strength(right)
    if leftKey > rightKey:
        return 1
    if leftKey < rightKey:
        return -1
    return 0


def trickStrength(cards, leadSuit: str) -> tuple:
    """收口用强度：不跟领出花色的一律按垫牌处理（07 §2.6「垫牌恒为最小」）。"""
    if not followsSuit(cards, leadSuit):
        return (CATEGORY_DISCARD,)
    return strength(cards)


def trickWinner(leadSuit: str, plays) -> int:
    """返回本轮赢家的下标（`plays` 为按出牌顺序排列的手牌列表）。

    同强度时**先出者大**（07 §2.6「同级先出为大」），因此只在严格更大时替换。
    """
    best = 0
    bestKey = None
    for index, cards in enumerate(plays or ()):
        key = trickStrength(cards, leadSuit)
        if bestKey is None or key > bestKey:
            bestKey, best = key, index
    return best
