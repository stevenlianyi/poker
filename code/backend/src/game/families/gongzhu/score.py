"""拱猪 计分（07 §2.8，必须逐字实现）。

```
w      = 未亮 1 · 暗亮 2 · 明亮 4                  // 逐张求和
猪分   = −100 × Σ w(猪)                            // 满贯翻正
羊分   = +100 × Σ w(羊)
红桃分 = 红桃基础分 × max(w of 红桃A)              // 不逐张，取最高权重
mT     = Σ w'(变压器)，w'(未亮)=0；Σ=0 时取 1
S      = 猪分 + 羊分 + 红桃分
得分   = 满贯/满红翻正后 × mT；只收到变压器（空压）时 = 25 × mT
```

三套细节别串用（07 §2.5「三套细节别串用」）：猪/羊/变压器逐张求和；红桃 A 取最高权重；
变压器未亮权重为 0（两张都未亮时 mT = 1，不是 2）。

单局分 ×1 直接累加，不做 ×12 折算（07 §2.11 定稿）。
"""

from __future__ import annotations

from game.cards import RANK_ACE, RANK_JACK, RANK_KING, RANK_QUEEN, RANK_TWO
from game.families.gongzhu.reveal import (
    isHeart,
    isHeartAce,
    isPig,
    isSheep,
    isTransformer,
    stateOf,
    transformerWeight,
    weight,
)

__all__ = [
    "BLANK_SQUEEZE_BASE",
    "PIG_POINT",
    "SHEEP_POINT",
    "heartBase",
    "heartPoints",
    "settleRound",
    "settleSeat",
]

PIG_POINT = -100
SHEEP_POINT = 100

# 空压基数（07 §2.8 第五步）
BLANK_SQUEEZE_BASE = 25

# 红桃单张基础分（07 §2.3）：A −50、K −40、Q −30、J −20、10~5 各 −10、4~2 为 0
_HEART_POINTS = {
    RANK_ACE: -50,
    RANK_KING: -40,
    RANK_QUEEN: -30,
    RANK_JACK: -20,
    10: -10,
    9: -10,
    8: -10,
    7: -10,
    6: -10,
    5: -10,
    4: 0,
    3: 0,
    RANK_TWO: 0,
}

# 一副牌的红桃张数与基数（07 §2.3：一副 −200、两副 −400）
HEARTS_PER_DECK = 13


def heartPoints(rank: int) -> int:
    return _HEART_POINTS.get(int(rank), 0)


def heartBase(cards) -> int:
    """红桃基础分（负数）：逐张相加，一副合计 −200、两副 −400。"""
    return sum(heartPoints(card.rank) for card in cards if isHeart(card))


def settleSeat(cards, states: dict, decks: int) -> dict:
    """单个座位本局得分与明细（`cards` 为该座位收到的全部牌）。"""
    captured = list(cards or ())
    pigCards = [card for card in captured if isPig(card)]
    sheepCards = [card for card in captured if isSheep(card)]
    heartCards = [card for card in captured if isHeart(card)]
    transformerCards = [card for card in captured if isTransformer(card)]

    pigWeight = sum(weight(stateOf(states, card.id)) for card in pigCards)
    sheepWeight = sum(weight(stateOf(states, card.id)) for card in sheepCards)
    transformerMultiplier = sum(
        transformerWeight(stateOf(states, card.id)) for card in transformerCards
    )
    if transformerMultiplier == 0:
        transformerMultiplier = 1  # 未亮不放大（07 §2.5.1）

    heartAceWeights = [weight(stateOf(states, card.id)) for card in heartCards if isHeartAce(card)]
    heartMultiplier = max(heartAceWeights) if heartAceWeights else 1

    base = heartBase(heartCards)
    # 满红 = 收齐本副全部红桃 13N 张；满贯 = 再收齐全部猪、羊、变压器
    allRed = len(heartCards) == HEARTS_PER_DECK * int(decks)
    slam = (
        allRed
        and len(pigCards) == int(decks)
        and len(sheepCards) == int(decks)
        and len(transformerCards) == int(decks)
    )

    pigScore = (abs(PIG_POINT) if slam else PIG_POINT) * pigWeight
    sheepScore = SHEEP_POINT * sheepWeight
    heartScore = (abs(base) if allRed else base) * heartMultiplier
    total = pigScore + sheepScore + heartScore

    blankSqueeze = bool(transformerCards) and len(captured) == len(transformerCards)
    if not transformerCards:
        score = total
    elif blankSqueeze:
        score = BLANK_SQUEEZE_BASE * transformerMultiplier
    else:
        score = total * transformerMultiplier

    return {
        "pig": pigScore,
        "sheep": sheepScore,
        "heart": heartScore,
        "s": total,
        "mt": transformerMultiplier,
        "score": int(score),
        "slam": bool(slam),
        "all_red": bool(allRed),
        "blank_squeeze": blankSqueeze,
        "pig_count": len(pigCards),
        "sheep_count": len(sheepCards),
        "heart_count": len(heartCards),
        "transformer_count": len(transformerCards),
        "captured_count": len(captured),
    }


def settleRound(capturedPerSeat, states: dict, decks: int) -> dict:
    """四家本局结算：`{"score_delta": [..4], "detail": {"seats": [..4], ...}}`。"""
    seats = [settleSeat(cards, states, decks) for cards in capturedPerSeat]
    return {
        "score_delta": [item["score"] for item in seats],
        "detail": {
            "decks": int(decks),
            "seats": seats,
            "score_multiplier": 1,
            "reveal_weight": {"none": 1, "dim": 2, "bright": 4},
        },
    }
