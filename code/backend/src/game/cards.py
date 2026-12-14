"""牌与牌堆（07 §0.1、03 §5.4）：纯数据 + 确定性洗牌。

纪律（03 §5.2）：
  - 不触库、不读环境变量、不碰时钟、不写文件；
  - 随机只有一个来源：调用方传入的 `seed`（07 §0.3），洗牌算法固定为 `v1`，
    改算法必须把快照 `snapshotVersion` +1，否则历史回放漂移。

牌实例 ID 形如 `SQ#0`（花色字母 + 点数标签 + `#` + 副序号）：同一点数跨副不合并，
与 07 §2.5.1 的亮牌标记结构一致（03 §5.4）。

点数口径按 07 §0.1：`3..10` 直接对应点数，`11=J`、`12=Q`、`13=K`、`14=A`、`15=2`。
注意 15（即「2」）在升级/掼蛋里最大、在拱猪里最小，比较时必须走 `orderRank`，
不能直接比 `rank`。
"""

from __future__ import annotations

import random
from dataclasses import dataclass

__all__ = [
    "Card",
    "RANK_ACE",
    "RANK_JACK",
    "RANK_JOKER_BIG",
    "RANK_JOKER_SMALL",
    "RANK_KING",
    "RANK_QUEEN",
    "RANK_TWO",
    "SHUFFLE_ALGORITHM",
    "SUITS",
    "SUIT_CLUB",
    "SUIT_DIAMOND",
    "SUIT_HEART",
    "SUIT_JOKER",
    "SUIT_SPADE",
    "buildDeck",
    "cardID",
    "cardKey",
    "cardText",
    "cardsText",
    "deal",
    "indexByID",
    "orderRank",
    "rankLabel",
    "rankOfLabel",
    "shuffle",
    "sortHand",
    "suitName",
    "SUIT_NAMES",
]

# ---------------------------------------------------------------- 花色与点数

SUIT_SPADE = "S"
SUIT_HEART = "H"
SUIT_CLUB = "C"
SUIT_DIAMOND = "D"
SUIT_JOKER = "JOKER"

# 07 §0.1 的花色顺序（拱猪的亮牌面板与手牌排序都按这个顺序展示）
SUITS = (SUIT_SPADE, SUIT_HEART, SUIT_CLUB, SUIT_DIAMOND)

# 花色中文叫法（07 §0.1、05 §5.1）：动作 label、错误提示与桌头胶囊共用一套口径
SUIT_NAMES = {
    SUIT_SPADE: "黑桃",
    SUIT_HEART: "红桃",
    SUIT_CLUB: "梅花",
    SUIT_DIAMOND: "方片",
}

RANK_JACK = 11
RANK_QUEEN = 12
RANK_KING = 13
RANK_ACE = 14
RANK_TWO = 15  # 07 §0.1：rank 15 表示「2」
RANK_JOKER_SMALL = 16
RANK_JOKER_BIG = 17

# 一副牌的点数集合：3..K、A、2（2 用 15 表示）
DECK_RANKS = (3, 4, 5, 6, 7, 8, 9, 10, RANK_JACK, RANK_QUEEN, RANK_KING, RANK_ACE, RANK_TWO)

_RANK_LABELS = {
    RANK_JACK: "J",
    RANK_QUEEN: "Q",
    RANK_KING: "K",
    RANK_ACE: "A",
    RANK_TWO: "2",
    RANK_JOKER_SMALL: "JOKER_S",
    RANK_JOKER_BIG: "JOKER_B",
}
_LABEL_RANKS = {label: rank for rank, label in _RANK_LABELS.items()}

# 洗牌算法标识（03 §5.4）：换算法 = 快照版本 +1，不允许「按新算法重算旧局」
SHUFFLE_ALGORITHM = "v1"


def rankLabel(rank: int) -> str:
    """点数 → 牌面标签（`S`+`Q` = `SQ`，`S`+`15` = `S2`）。"""
    value = int(rank)
    return _RANK_LABELS.get(value, str(value))


def rankOfLabel(label: str) -> int:
    """牌面标签 → 点数（`Q` → 12，`2` → 15，`10` → 10）。"""
    text = str(label or "").strip().upper()
    if text in _LABEL_RANKS:
        return _LABEL_RANKS[text]
    return int(text)


def orderRank(rank: int) -> int:
    """比大小用的点数序：`2`（rank 15）最小，其余按点数（07 §2.6「AA > … > 22」）。"""
    value = int(rank)
    return 2 if value == RANK_TWO else value


def cardKey(suit: str, rank: int) -> str:
    """不含副序号的牌键（`SQ` / `S10` / `D2` / `JOKER_BIG`）。

    王的键按 05 §5.1 的 56 个 `card_key` 固定为 `JOKER_SMALL` / `JOKER_BIG`
    （**名称按颜色、规则按大小**，不得互换），因此不能走「花色 + 点数标签」的拼法。
    """
    if suit == SUIT_JOKER:
        return "JOKER_BIG" if int(rank) == RANK_JOKER_BIG else "JOKER_SMALL"
    return f"{suit}{rankLabel(rank)}"


def cardID(suit: str, rank: int, deck: int = 0) -> str:
    """牌实例 ID（`SQ#0`）。"""
    return f"{cardKey(suit, rank)}#{int(deck)}"


def suitName(suit: str | None) -> str:
    """花色字母 → 中文叫法（`C` → `梅花`）；王与未知花色返回空串。"""
    return SUIT_NAMES.get(str(suit or "").upper(), "")


def cardText(value: str) -> str:
    """牌键 / 牌实例 ID → 中文叫法（动作 label 与错误提示统一走这里）。

    `C9` → `梅花9`、`SQ#0` → `黑桃Q`、`JOKER_BIG` → `大王`。
    花色与点数按 07 §0.1 的口径（「梅花」不是「草花」，2 就是 2），
    未知键原样返回：服务端下发什么就显示什么，不猜规则。
    """
    text = str(value or "").strip().upper()
    key = text.split("#")[0]
    if key == "JOKER_BIG":
        return "大王"
    if key == "JOKER_SMALL":
        return "小王"
    name = SUIT_NAMES.get(key[:1], "")
    return f"{name}{key[1:]}" if name and len(key) > 1 else text


def cardsText(cards) -> str:
    """多张牌 → `梅花9 方片4`（接受 `Card` 或牌键字符串，空格分隔）。"""
    parts = []
    for card in cards or ():
        parts.append(cardText(getattr(card, "key", card)))
    return " ".join(parts)


# ---------------------------------------------------------------- 牌


@dataclass(frozen=True, slots=True)
class Card:
    """一张牌。`id` 全局唯一（同点数跨副不合并，03 §5.4）。"""

    id: str
    suit: str
    rank: int
    deck: int

    @property
    def key(self) -> str:
        return cardKey(self.suit, self.rank)

    @property
    def order(self) -> int:
        return orderRank(self.rank)

    @property
    def isJoker(self) -> bool:
        return self.suit == SUIT_JOKER

    def asDict(self) -> dict:
        return {"id": self.id, "suit": self.suit, "rank": self.rank, "deck": self.deck}

    def __str__(self) -> str:  # 日志友好
        return self.id


# ---------------------------------------------------------------- 牌堆


def buildDeck(decks: int = 1, jokerCount: int = 0) -> list[Card]:
    """建牌堆：`52 × decks` 张，`jokerCount` 为**每副**的王张数（拱猪恒 0）。

    拱猪两副 104 张、一副 52 张，且必须剔除全部王（07 §2.2、07 §5.3）。
    """
    count = int(decks)
    if count <= 0:
        raise ValueError("副数必须为正整数")
    cards: list[Card] = []
    for deckIndex in range(count):
        for suit in SUITS:
            for rank in DECK_RANKS:
                cards.append(Card(cardID(suit, rank, deckIndex), suit, rank, deckIndex))
        if int(jokerCount) >= 2:
            cards.append(Card(cardID(SUIT_JOKER, RANK_JOKER_SMALL, deckIndex), SUIT_JOKER, RANK_JOKER_SMALL, deckIndex))
            cards.append(Card(cardID(SUIT_JOKER, RANK_JOKER_BIG, deckIndex), SUIT_JOKER, RANK_JOKER_BIG, deckIndex))
    return cards


def shuffle(cards, seed: int) -> list[Card]:
    """按 `seed` 洗牌（`random.Random(seed).shuffle`，算法 `v1`）：同 seed 必得同序。"""
    rng = random.Random(int(seed))
    result = list(cards)
    rng.shuffle(result)
    return result


def deal(cards, players: int = 4, startSeat: int = 0) -> list[list[Card]]:
    """逆时针逐张发牌（07 §2.4）：第 i 张给 `(startSeat + i) % players`。

    发牌起点决定两副牌两张 ♣2 分属两人时谁先出（07 §2.4：
    「以本局发牌起点为基准逆时针先遇到者先出」），因此发牌顺序不能改成整段切分。
    """
    count = int(players)
    if count <= 0:
        raise ValueError("人数必须为正整数")
    hands: list[list[Card]] = [[] for _ in range(count)]
    offset = int(startSeat) % count
    for index, card in enumerate(cards):
        hands[(offset + index) % count].append(card)
    return hands


def indexByID(cards) -> dict[str, Card]:
    """`id -> Card` 索引（校验「牌不在手牌中」用）。"""
    return {card.id: card for card in cards}


def sortHand(cards, suitOrder=SUITS) -> list[Card]:
    """手牌排序：先按花色固定序，再按点数从大到小（`2` 最小）。展示用，不影响规则。"""
    order = {suit: index for index, suit in enumerate(suitOrder)}
    return sorted(
        cards,
        key=lambda card: (order.get(card.suit, len(order)), -card.order, card.deck),
    )
