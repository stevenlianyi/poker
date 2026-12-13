"""升级(双扣) 的级牌与主牌序（07 §1.2、§1.3、§1.5）。

两套牌力序，全部由 `TrumpContext` 一处给出，其余模块（patterns / follow / trick）只读它，
不再各自判断「是不是主牌」：

**有主局**（打 7、主 ♠，从大到小，07 §1.2）

```
大王 > 小王 > 主7(♠7) > 副7(♥7 ♣7 ♦7) > ♠A > ♠K > … > ♠2 > 副牌A > … > 副牌2
```

- 主级牌 > 副级牌 > 主花色 A：级牌被抽到主牌区，**主花色里 7 这个位置空出来**，
  于是 ♠6 与 ♠8 在主序里相邻（07 §1.2「级牌不能与同花色的副牌组成拖拉机」）。
- 主序相邻的**不同级**可以连对：`♠7♠7 + ♥7♥7`、`小王小王 + ♠7♠7 + ♥7♥7`
  （07 §1.5 表 2/3/4）—— 因为本模块把「副级(24) → 主级(25) → 小王(26) → 大王(27)」
  放在同一条连续阶梯上。

**无主局**（亮王，07 §1.2）

```
大王 > 小王 > A > K > … > 8 > 7 > 6 > … > 2
```

- 主花色为空，**主牌只有 `2N` 张王**；级牌降为普通点数（与同点数的其它花色完全等价）。
- `level_as_trump_in_no_trump=true` 时级牌也算主牌（`王 + 级牌`），默认关闭。

牌力序用**组内连续下标**表达：`index()` 相差 1 即「相邻级别」，拖拉机判定只看它
（`patterns.isTractor`）。跨组不可连对，因此下标只在同组内有意义。

点数口径按 07 §0.1：`rank 15` 表示「2」，`orderRank()` 把 2 折成最小；
级牌用**级别号** 2…14 表达（`levelRank()` 负责与 `rank` 互换）。
"""

from __future__ import annotations

from game.cards import (
    DECK_RANKS,
    RANK_JOKER_BIG,
    RANK_JOKER_SMALL,
    RANK_TWO,
    orderRank,
    rankLabel,
)

__all__ = [
    "GROUP_TRUMP",
    "SUIT_GLYPHS",
    "SUIT_NAMES",
    "SUIT_ORDER",
    "TRUMP_MODE_NO_TRUMP",
    "TRUMP_MODE_SUIT",
    "TrumpContext",
    "levelRank",
    "rankLevel",
    "suitGlyph",
    "suitName",
]

# 主牌在 `group()` 里的组名；非主牌直接用花色字母
GROUP_TRUMP = "T"

TRUMP_MODE_SUIT = "suit"
TRUMP_MODE_NO_TRUMP = "noTrump"

# 07 §1.3 的定主优先级：黑桃 > 红桃 > 梅花 > 方片（同张数反主时比花色）
SUIT_ORDER = ("S", "H", "C", "D")

SUIT_NAMES = {"S": "黑桃", "H": "红桃", "C": "梅花", "D": "方片"}
SUIT_GLYPHS = {"S": "♠", "H": "♥", "C": "♣", "D": "♦"}

# 有主局主序的固定档位（下标 0..23 是 24 张点数牌，24 起是级牌与王）
_OFF_LEVEL_INDEX = 24
_MAIN_LEVEL_INDEX = 25
_JOKER_SMALL_INDEX = 26
_JOKER_BIG_INDEX = 27
_MAIN_SUIT_OFFSET = 12

# 无主局：点数牌 0..12，级牌（可选）98，小王 99，大王 100
_NO_TRUMP_LEVEL_INDEX = 98
_NO_TRUMP_SMALL_INDEX = 99
_NO_TRUMP_BIG_INDEX = 100

# 比大小用的组间偏置（同组才可比，偏置只是让「主 > 副」在日志里一眼可见）
_TRUMP_BIAS = 1000
_PLAIN_BIAS = 100


def levelRank(level: int) -> int:
    """级别号（2…14）→ 牌面 `rank`（2 用 15 表示，07 §0.1）。"""
    value = int(level)
    return RANK_TWO if value == 2 else value


def rankLevel(rank: int) -> int:
    """牌面 `rank` → 级别号（15 → 2）。"""
    value = int(rank)
    return 2 if value == RANK_TWO else value


def suitName(suit: str | None) -> str:
    return SUIT_NAMES.get(str(suit or ""), "")


def suitGlyph(suit: str | None) -> str:
    return SUIT_GLYPHS.get(str(suit or ""), "")


def _rankLadder(levelRankValue: int) -> list[int]:
    """组内点数阶梯（升序）：2…A 去掉级牌（07 §1.2「级牌不入副牌连对」）。"""
    return [rank for rank in sorted(DECK_RANKS, key=orderRank) if rank != levelRankValue]


class TrumpContext:
    """一局的级牌 / 主花色 / 主牌模式（07 §1.2）。`suit=None` 即无主局。"""

    def __init__(self, level: int, suit: str | None, levelAsTrump: bool = False,
                 decks: int = 2):
        self.level = int(level)
        if self.level < 2 or self.level > 14:
            raise ValueError("级牌必须在 2…14 之间")
        self.level_rank = levelRank(self.level)
        self.suit = suit if str(suit or "") in SUIT_ORDER else None
        self.no_trump = self.suit is None
        # 只有无主局才谈得上「级牌作主」（07 §1.2 配置项 levelAsTrump）
        self.level_as_trump = bool(levelAsTrump) and self.no_trump
        self.decks = int(decks)
        # 阶梯是否剔除级牌：有主局恒剔除（07 §1.2「级牌不能与同花色的副牌组成拖拉机」）；
        # 无主局级牌降为普通点数，只有 `level_as_trump_in_no_trump=true` 时才抽到主牌区。
        dropLevel = (not self.no_trump) or self.level_as_trump
        self._ladder = (
            _rankLadder(self.level_rank)
            if dropLevel
            else sorted(DECK_RANKS, key=orderRank)
        )
        self._indexOf = {rank: index for index, rank in enumerate(self._ladder)}

    # ------------------------------------------------------------ 基本判定

    @property
    def mode(self) -> str:
        return TRUMP_MODE_NO_TRUMP if self.no_trump else TRUMP_MODE_SUIT

    def isJoker(self, card) -> bool:
        return int(card.rank) in (RANK_JOKER_SMALL, RANK_JOKER_BIG)

    def isLevel(self, card) -> bool:
        """是否级牌（不看是否主牌）。"""
        return int(card.rank) == self.level_rank

    def isTrump(self, card) -> bool:
        """是否主牌（07 §1.2 的两种主牌模式）。"""
        if self.isJoker(card):
            return True
        if self.isLevel(card):
            if self.no_trump:
                return self.level_as_trump
            return True
        if self.no_trump:
            return False
        return card.suit == self.suit

    def isMainLevel(self, card) -> bool:
        """主级牌（有主局：级牌且花色为主花色）。"""
        return (not self.no_trump) and self.isLevel(card) and card.suit == self.suit

    def isOffLevel(self, card) -> bool:
        """副级牌（有主局：级牌但花色不是主花色）。"""
        return (not self.no_trump) and self.isLevel(card) and card.suit != self.suit

    def group(self, card) -> str:
        """牌型分组：主牌统一为 `T`，副牌按花色分组（拖拉机/甩牌只在同组内成立）。"""
        return GROUP_TRUMP if self.isTrump(card) else card.suit

    # ------------------------------------------------------------ 牌力序

    def index(self, card) -> int:
        """组内连续下标：同组内相差 1 即「相邻级别」（拖拉机判定用）。"""
        rank = int(card.rank)
        if self.no_trump:
            if rank == RANK_JOKER_BIG:
                return _NO_TRUMP_BIG_INDEX
            if rank == RANK_JOKER_SMALL:
                return _NO_TRUMP_SMALL_INDEX
            if self.level_as_trump and self.isLevel(card):
                return _NO_TRUMP_LEVEL_INDEX
            return self._indexOf.get(rank, -1)
        if rank == RANK_JOKER_BIG:
            return _JOKER_BIG_INDEX
        if rank == RANK_JOKER_SMALL:
            return _JOKER_SMALL_INDEX
        if self.isLevel(card):
            return _MAIN_LEVEL_INDEX if card.suit == self.suit else _OFF_LEVEL_INDEX
        base = 0 if card.suit != self.suit else _MAIN_SUIT_OFFSET
        return base + self._indexOf.get(rank, -1)

    def power(self, card) -> int:
        """比大小用牌力：主牌恒大于副牌，组内按 `index()` 升序。"""
        bias = _TRUMP_BIAS if self.isTrump(card) else _PLAIN_BIAS
        return bias + self.index(card)

    def top(self, cards) -> int:
        """一组牌的最大牌力（展示用 `pattern.key_rank`）。"""
        return max((self.power(card) for card in cards), default=0)

    # ------------------------------------------------------------ 视图

    def trumpCount(self) -> int:
        """主牌张数（07 §1.2 表）。

        - 无主局：`2N`（只有王）；`level_as_trump_in_no_trump=true` 时再加 `4N` 张级牌。
        - 有主局：主花色 `13N` + 副级牌 `3N` + 王 `2N` = `18N`。
        """
        if self.no_trump:
            return 2 * self.decks + (4 * self.decks if self.level_as_trump else 0)
        return 18 * self.decks

    def describe(self) -> dict:
        """桌头展示口径（05 §4.5.2）：级牌 + 主花色 / 无主胶囊。"""
        return {
            "mode": self.mode,
            "no_trump": bool(self.no_trump),
            "level": self.level,
            "level_label": rankLabel(self.level_rank),
            "suit": self.suit,
            "suit_name": suitName(self.suit),
            "suit_glyph": suitGlyph(self.suit),
            "level_as_trump": bool(self.level_as_trump),
            "trump_count": self.trumpCount(),
        }

    def __repr__(self) -> str:  # 日志友好
        suit = self.suit or "无主"
        return f"Trump(level={rankLabel(self.level_rank)}, suit={suit})"
