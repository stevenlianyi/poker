"""拱猪 亮牌三态与逼亮（07 §2.5、§2.5.1、§2.10）。

标记粒度是**每张牌独立**，不得整类合并（07 §5.3 校验清单）：

| `reveal` | 含义 | 权重 | 出牌限制 |
|---|---|---|---|
| `none` | 未亮 | 1（变压器按 0） | 无 |
| `dim` | 暗亮（只报「亮了 n 张」） | 2 | 无 |
| `bright` | 明亮（亮出牌面） | 4 | 有（07 §2.5/2.6） |

隐私红线：`dim` 不得向他人泄露牌面，`public_state` 只给「n 张暗亮」计数。
「不亮牌」（`reveal_skip`，I2）**不新增第四态**：声明不亮的牌仍是 `none`，跳过只由
`engine` 的按座位集合记录，本模块不做跳过判定，逼亮（`forcedCard`）也不豁免。
本模块只做状态与权重计算，不碰 IO。
"""

from __future__ import annotations

from game.base import EngineError
from game.cards import (
    RANK_ACE,
    RANK_JACK,
    RANK_QUEEN,
    SUIT_CLUB,
    SUIT_DIAMOND,
    SUIT_HEART,
    SUIT_SPADE,
    cardText,
)

__all__ = [
    "REVEAL_BRIGHT",
    "REVEAL_DIM",
    "REVEAL_NONE",
    "REVEAL_STATES",
    "TRANSFORMER_WEIGHT",
    "WEIGHT",
    "applyReveal",
    "brightIDs",
    "countStates",
    "forcedCard",
    "initialStates",
    "isRevealable",
    "pendingRevealableIDs",
    "revealableIDs",
    "stateOf",
    "transformerWeight",
    "validateReveal",
    "weight",
]

REVEAL_NONE = "none"
REVEAL_DIM = "dim"
REVEAL_BRIGHT = "bright"
REVEAL_STATES = (REVEAL_NONE, REVEAL_DIM, REVEAL_BRIGHT)

# 单张权重（07 §2.5.1）
WEIGHT = {REVEAL_NONE: 1, REVEAL_DIM: 2, REVEAL_BRIGHT: 4}

# 变压器权重：未亮不放大（07 §2.5「变压器 ♣10」行）
TRANSFORMER_WEIGHT = {REVEAL_NONE: 0, REVEAL_DIM: 2, REVEAL_BRIGHT: 4}

# 可亮的四类牌（07 §2.5）：猪 ♠Q、羊 ♦J、变压器 ♣10、红桃 A ♥A
_REVEALABLE = (
    (SUIT_SPADE, RANK_QUEEN),
    (SUIT_DIAMOND, RANK_JACK),
    (SUIT_CLUB, 10),
    (SUIT_HEART, RANK_ACE),
)

# 逼亮阈值：4N 张可亮牌里已有 4N−1 张亮出，最后一张强制明亮（07 §2.5「逼亮」）
FORCE_REVEAL_REMAINING = 1


def isRevealable(card) -> bool:
    """是否属于可亮的四类牌（07 §2.5）。"""
    return (card.suit, int(card.rank)) in _REVEALABLE


def isTransformer(card) -> bool:
    return card.suit == SUIT_CLUB and int(card.rank) == 10


def isPig(card) -> bool:
    return card.suit == SUIT_SPADE and int(card.rank) == RANK_QUEEN


def isSheep(card) -> bool:
    return card.suit == SUIT_DIAMOND and int(card.rank) == RANK_JACK


def isHeart(card) -> bool:
    return card.suit == SUIT_HEART


def isHeartAce(card) -> bool:
    return card.suit == SUIT_HEART and int(card.rank) == RANK_ACE


def revealableIDs(cards) -> list[str]:
    """一手/一堆牌里可亮牌的实例 ID（保持输入顺序）。"""
    return [card.id for card in cards if isRevealable(card)]


def initialStates(cards) -> dict[str, str]:
    """全部可亮牌的初始三态（只有可亮牌进表，其余牌没有 `reveal`）。"""
    return {card.id: REVEAL_NONE for card in cards if isRevealable(card)}


def stateOf(states: dict[str, str], cardID: str) -> str:
    return (states or {}).get(cardID, REVEAL_NONE)


def pendingRevealableIDs(cards, states: dict[str, str]) -> list[str]:
    """该手牌里**还没亮**的可亮牌实例 ID（保持输入顺序）。

    「不亮牌」（I2）不改变这个口径：声明不亮的牌仍是 `none`，因此仍算「未表态的牌」，
    逼亮若落在它身上照旧强制明亮（07 §2.5「逼亮」不设豁免）。
    """
    return [
        card.id
        for card in cards
        if isRevealable(card) and stateOf(states, card.id) == REVEAL_NONE
    ]


def weight(state: str) -> int:
    return WEIGHT.get(state, WEIGHT[REVEAL_NONE])


def transformerWeight(state: str) -> int:
    return TRANSFORMER_WEIGHT.get(state, 0)


def countStates(states: dict[str, str]) -> dict:
    """`{"bright": n, "dim": n}`：对手端只看到这两个计数（07 §2.5.1 UI 要求）。"""
    bright = sum(1 for value in (states or {}).values() if value == REVEAL_BRIGHT)
    dim = sum(1 for value in (states or {}).values() if value == REVEAL_DIM)
    return {"bright": bright, "dim": dim}


def brightIDs(cards, states: dict[str, str]) -> list[str]:
    """该手牌里已明亮的牌（明亮 = 牌面公开，可以下发给所有人）。"""
    return [card.id for card in cards if stateOf(states, card.id) == REVEAL_BRIGHT]


def validateReveal(states: dict[str, str], handIDs, cardIDs, mode: str, allowDim: bool = True) -> None:
    """校验亮牌动作，不合法抛 `EngineError`（04 §10.2 `BAD_REVEAL`）。

    - 只能亮**本副可亮的四类牌**，且必须在自己手里；
    - 同一张不能重复亮（幂等语义留给上层：重复亮同一张直接拒绝）；
    - `allow_dim_reveal=false` 时只允许明亮（07 §2.11）。
    """
    if mode not in (REVEAL_BRIGHT, REVEAL_DIM):
        raise EngineError("BAD_REVEAL", "亮牌方式只有明亮与暗亮")
    if mode == REVEAL_DIM and not allowDim:
        raise EngineError("BAD_REVEAL", "本场不允许暗亮，只能明亮")
    picked = list(cardIDs or ())
    if not picked:
        raise EngineError("BAD_REVEAL", "没有选择要亮的牌")
    if len(set(picked)) != len(picked):
        raise EngineError("BAD_REVEAL", "同一张牌不能重复亮")
    hand = set(handIDs or ())
    for cardID in picked:
        if cardID not in hand:
            raise EngineError("NOT_IN_HAND", f"{cardText(cardID)} 不在你的手牌中")
        if cardID not in (states or {}):
            raise EngineError(
                "BAD_REVEAL",
                f"{cardText(cardID)} 不是可亮的牌（只有猪、羊、变压器、红桃 A 可亮）",
            )
        if stateOf(states, cardID) != REVEAL_NONE:
            raise EngineError("BAD_REVEAL", f"{cardText(cardID)} 已经亮过了")


def applyReveal(states: dict[str, str], cardIDs, mode: str) -> dict[str, str]:
    """返回新的状态表（不改入参，保持纯函数）。"""
    updated = dict(states or {})
    for cardID in cardIDs or ():
        updated[cardID] = mode
    return updated


def forcedCard(states: dict[str, str]) -> str | None:
    """逼亮判定（07 §2.5）：只剩 1 张可亮牌没亮时，返回该牌 ID。

    两副牌共 4N 张可亮牌，因此两副是「已亮 7 张 → 第 8 张强制明亮」，
    一副就是「已亮 3 张 → 第 4 张强制明亮」，与 07 §5.4 金用例一致。
    """
    pending = [cardID for cardID, value in (states or {}).items() if value == REVEAL_NONE]
    if len(pending) == FORCE_REVEAL_REMAINING:
        return pending[0]
    return None
