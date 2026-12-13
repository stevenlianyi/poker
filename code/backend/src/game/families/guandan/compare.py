"""掼蛋的大小与压制（07 §3.4）。

炸弹层级（07 §3.4，从低到高）：

```
4 张炸 < 5 张炸 < 同花顺 < 6 张炸 < 7 张炸 < 8 张炸 < 天王炸
```

口诀：**天王炸 > 6 张及以上炸弹 > 同花顺 > 5 张及以下炸弹 > 普通牌型**。
因此「层级」是唯一的一等公民，普通牌型统一记 0 层，再按同型同张数比点数：

1. 普通牌型：同型 + 同张数才可比，比关键点数；顺子/同花顺只同张数可比（5 张不能压 6 张）；
2. 炸弹：张数多者大，同张数比点数（级牌炸弹 > A 炸）；
3. 同花顺之间同张数比最大牌，花色无大小；
4. 同点同型先出为大（`beats()` 只在**严格更大**时成立）。
"""

from __future__ import annotations

from game.families.guandan.patterns import (
    KIND_BOMB,
    KIND_JOKER_BOMB,
    KIND_STRAIGHT_FLUSH,
)

__all__ = [
    "BOMB_TIER",
    "TIER_JOKER_BOMB",
    "TIER_NORMAL",
    "TIER_STRAIGHT_FLUSH",
    "beats",
    "canFollow",
    "isBomb",
    "strengthKey",
    "tierOf",
]

TIER_NORMAL = 0
TIER_STRAIGHT_FLUSH = 3
TIER_JOKER_BOMB = 7

# 张数 → 层级（同花顺固定 3 层，单独判断）
BOMB_TIER = {4: 1, 5: 2, 6: 4, 7: 5, 8: 6}


def tierOf(pattern) -> int:
    """牌型的比较层级：普通牌型 0，炸弹看张数，同花顺 3，天王炸 7。"""
    if pattern is None:
        return -1
    if pattern.kind == KIND_JOKER_BOMB:
        return TIER_JOKER_BOMB
    if pattern.kind == KIND_STRAIGHT_FLUSH:
        return TIER_STRAIGHT_FLUSH
    if pattern.kind == KIND_BOMB:
        return BOMB_TIER.get(int(pattern.count), 6)
    return TIER_NORMAL


def isBomb(pattern) -> bool:
    return tierOf(pattern) > 0


def strengthKey(pattern) -> tuple:
    """候选择优口径（07 §3.5「取能成立且最大」）：层级 → 张数 → 关键点数。"""
    if pattern is None:
        return (-1, 0, 0)
    return (tierOf(pattern), int(pattern.count), int(pattern.key_rank))


def beats(candidate, best) -> bool:
    """`candidate` 是否严格压过 `best`（同点同型不算压过，先出为大）。"""
    if candidate is None or best is None:
        return False
    candidateTier = tierOf(candidate)
    bestTier = tierOf(best)
    if candidateTier != bestTier:
        return candidateTier > bestTier
    if candidateTier == TIER_NORMAL:
        if candidate.kind != best.kind:
            return False
        if int(candidate.count) != int(best.count):
            return False
        return int(candidate.key_rank) > int(best.key_rank)
    # 炸弹层：同层必须同类、同张数（同花顺 5 张与 6 张不可比，07 §3.4）
    if candidate.kind != best.kind:
        return False
    if int(candidate.count) != int(best.count):
        return False
    return int(candidate.key_rank) > int(best.key_rank)


def canFollow(lead, candidate) -> bool:
    """跟牌是否合法：压过领出即可（普通牌型同型同张数，炸弹按层级）。"""
    return beats(candidate, lead)
