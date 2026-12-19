"""掼蛋牌型的数据结构与基础口径（07 §3.2–§3.4）。

本模块只做**无副作用的原语**：点数序、序列窗口、牌堆分组、牌型数据结构。
「这组牌算什么」由 `wild.solve()` 给出（逢人配要多解求解，见 07 §3.5），
「谁压谁」由 `compare.beats()` 给出（炸弹层级见 07 §3.4）。

牌点序（07 §3.2，以打 10 为例）：

```
大王 > 小王 > 级牌(10) > A > K > Q > J > 9 > 8 > 7 > 6 > 5 > 4 > 3 > 2
```

即 `powerRank()`：`王` 用 16/17，级牌固定 15，`2`（rank 15）落到 2。

**序列牌型仍按原点数**（07 §3.2）：打 10 时 `9-10-J-Q-K` 仍是顺子；
打 A 时 A 可作 `10JQKA` 的最大、也可作 `A2345` 的 1。因此顺子/连对/钢板
走 `seqWindows()` 的 1..14 取值空间，与 `powerRank()` 无关：

| 取值 | 1 | 2 | 3 | … | 13 | 14 |
| --- | --- | --- | --- | --- | --- | --- |
| 牌 | A | 2 | 3 | … | K | A |

同一组牌里 A 不能同时当 1 和 14（那需要 14 个不同点数，已超出 13 个点数的牌堆）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from game.cards import (
    RANK_ACE,
    RANK_JOKER_BIG,
    RANK_JOKER_SMALL,
    RANK_TWO,
    SUIT_HEART,
    rankLabel,
)

__all__ = [
    "KIND_BOMB",
    "KIND_CONSECUTIVE_PAIRS",
    "KIND_FOUR_TWO",
    "KIND_JOKER_BOMB",
    "KIND_PAIR",
    "KIND_SINGLE",
    "KIND_STEEL_PLATE",
    "KIND_STRAIGHT",
    "KIND_STRAIGHT_FLUSH",
    "KIND_TRIPLE",
    "KIND_TRIPLE_ONE",
    "KIND_TRIPLE_PAIR",
    "LABELS",
    "LEVEL_POWER",
    "MAX_BOMB",
    "MIN_STRAIGHT",
    "GuandanPattern",
    "isJoker",
    "isWildCard",
    "levelRank",
    "naturalRankOfSeq",
    "powerRank",
    "rankGroups",
    "rankLabelOf",
    "seqValue",
    "seqWindows",
]

# 12 种牌型（07 §3.3；id 与 capability.patterns 冻结值一致）
KIND_SINGLE = "single"
KIND_PAIR = "pair"
KIND_TRIPLE = "triple"
KIND_TRIPLE_ONE = "triple_with_one"
KIND_TRIPLE_PAIR = "triple_with_pair"
KIND_FOUR_TWO = "four_with_two"
KIND_STRAIGHT = "straight"
KIND_STRAIGHT_FLUSH = "straight_flush"
KIND_CONSECUTIVE_PAIRS = "consecutive_pairs"
KIND_STEEL_PLATE = "steel_plate"
KIND_BOMB = "bomb"
KIND_JOKER_BOMB = "joker_bomb"

LABELS = {
    KIND_SINGLE: "单张",
    KIND_PAIR: "对子",
    KIND_TRIPLE: "三同张",
    KIND_TRIPLE_ONE: "三带一",
    KIND_TRIPLE_PAIR: "三带二",
    KIND_FOUR_TWO: "四带二",
    KIND_STRAIGHT: "顺子",
    KIND_STRAIGHT_FLUSH: "同花顺",
    KIND_CONSECUTIVE_PAIRS: "连对",
    KIND_STEEL_PLATE: "钢板",
    KIND_BOMB: "炸弹",
    KIND_JOKER_BOMB: "天王炸",
}

# 级牌在比大小里的固定档位（07 §3.2：级牌 > A）
LEVEL_POWER = 15
# 顺子/同花顺恰好 5 张（竞技掼蛋竞赛规则：五个牌点相邻的单张）
MIN_STRAIGHT = 5
# 炸弹 4–8 张（07 §3.3）
MAX_BOMB = 8
# 序列取值空间上限：1..14（A 两端各算一次）
_SEQ_MAX = 14


def rankLabelOf(rank: int) -> str:
    """点数 → 展示用牌面标签（`2` 显示成 `2` 而不是 `15`）。"""
    return rankLabel(int(rank))


def isJoker(card) -> bool:
    return card.suit == "JOKER"


def isWildCard(card, level: int) -> bool:
    """逢人配：红桃级牌（07 §3.5），每个级别恰好 2 张（2 副牌）。"""
    if isJoker(card):
        return False
    return card.suit == SUIT_HEART and int(card.rank) == levelRank(level)


def levelRank(level: int) -> int:
    """级牌展示值（2..14）→ 牌堆 rank：`2` 在牌堆里用 15 表示（07 §0.1）。

    漏掉这一步时打 2 会把 2 当最普通的牌、红桃 2 也不会成为逢人配。
    """
    value = int(level)
    return RANK_TWO if value == 2 else value


def powerRank(rank: int, level: int) -> int:
    """比大小用的档位：大王 17 > 小王 16 > 级牌 15 > A 14 > … > 3 > 2（07 §3.2）。"""
    value = int(rank)
    if value == RANK_JOKER_BIG:
        return 17
    if value == RANK_JOKER_SMALL:
        return 16
    if value == levelRank(level):
        return LEVEL_POWER
    if value == RANK_TWO:
        return 2
    return value


def seqValue(rank: int):
    """点数 → 序列取值（1..14）；王不入序列，返回 `None`。

    `2`（rank 15）→ 2；`A`（rank 14）→ 14（A2345 的 1 由 `seqWindows` 单独给出）。
    """
    value = int(rank)
    if value in (RANK_JOKER_BIG, RANK_JOKER_SMALL):
        return None
    if value == RANK_TWO:
        return 2
    if value == RANK_ACE:
        return 14
    return value


def naturalRankOfSeq(value: int) -> int:
    """序列取值 → 点数（1 是 A，2 是「2」，14 也是 A）。"""
    if value == 1:
        return RANK_ACE
    if value == 2:
        return RANK_TWO
    if value == 14:
        return RANK_ACE
    return int(value)


def seqWindows(length: int) -> list[tuple[int, ...]]:
    """长度 `length` 的全部连续序列（取值空间 1..14，两端 A 各一次）。

    `length=5` → `(1,2,3,4,5)`（A2345 最小）… `(10,11,12,13,14)`（10JQKA 最大）。
    """
    size = int(length)
    if size <= 0 or size > _SEQ_MAX - 1:
        return []
    return [tuple(range(start, start + size)) for start in range(1, _SEQ_MAX - size + 2)]


def rankGroups(cards) -> dict[int, list]:
    """按点数分组（不分花色，`07 §3.3` 的「同点」只看点数）。"""
    groups: dict[int, list] = {}
    for card in cards:
        groups.setdefault(int(card.rank), []).append(card)
    return groups


@dataclass(frozen=True)
class GuandanPattern:
    """一组牌的牌型描述（纯数据，供比较器、事件与日志使用）。

    - `key_rank`：比较用的关键点数（对子/三张/炸弹比点数，顺子比最大牌）**已是档位**
      （`powerRank` 之后的整数），可直接比大小；
    - `natural_rank`：这组牌「是什么点数」（补牌声明与日志用）；
    - `extra_rank`：三带一/三带二/四带二的配牌点数（0 表示任意配牌）；
    - `sequence`：顺子/同花顺/连对/钢板的点数序列（按点数，不是档位）；
    - `flush_suit`：同花顺的花色；
    - `wild_count` / `declared`：用了几张逢人配、每张代了什么（07 §3.5）。
    """

    kind: str
    count: int
    key_rank: int
    natural_rank: int = 0
    extra_rank: int = 0
    sequence: tuple = ()
    flush_suit: str | None = None
    wild_count: int = 0
    declared: tuple = ()

    @property
    def label(self) -> str:
        return LABELS.get(self.kind, self.kind)

    @property
    def is_bomb(self) -> bool:
        return self.kind in (KIND_BOMB, KIND_JOKER_BOMB, KIND_STRAIGHT_FLUSH)

    def asDict(self) -> dict:
        return {
            "kind": self.kind,
            "count": self.count,
            "key_rank": self.key_rank,
            "is_bomb": self.is_bomb,
            "wild_count": self.wild_count,
            "declared_wild": [dict(item) for item in self.declared],
            "label": self.label,
        }

    def describe(self) -> str:
        """可播报的中文短句（例：`6 张炸弹（6）`）。"""
        name = self.label
        if self.kind == KIND_BOMB:
            return f"{self.count} 张炸弹（{rankLabelOf(self.natural_rank)}）"
        if self.kind == KIND_JOKER_BOMB:
            return "天王炸"
        if self.kind in (KIND_STRAIGHT, KIND_STRAIGHT_FLUSH):
            top = self.sequence[-1] if self.sequence else 0
            return f"{self.count} 张{name}（至 {rankLabelOf(top)}）"
        if self.kind in (KIND_PAIR, KIND_TRIPLE, KIND_SINGLE):
            return f"{name}（{rankLabelOf(self.natural_rank)}）"
        return name
