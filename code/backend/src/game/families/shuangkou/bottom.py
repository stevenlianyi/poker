"""升级(双扣) 的底牌张数、底分与牌具参数（07 §1.1、§1.4）。

底牌张数**不是固定 8 张**（07 §1.1 定稿）：`B = 4N` 先向下调到
`(牌数 − B) % 人数 == 0` 且 `B ≥ 4`，调不到下方才向上调；算不出即配置非法。

| 场景 | 4N | 整除 | 实取 | 每人 |
| --- | --- | --- | --- | --- |
| 1 副 4 人（52） | 4 | 48%4=0 | 4 | 12 |
| 2 副 4 人（108） | 8 | 100%4=0 | 8 | 25 |
| 3 副 4 人（162） | 12 | 150%4=2 | **10** | 38 |
| 3 副 6 人（162） | 12 | 150%6=0 | 12 | 25 |
| 4 副 4 人（216） | 16 | 200%4=0 | 16 | 50 |

底分 = 新底牌（庄家扣回的那 `B` 张）里 5 / 10 / K 的分值合计（07 §1.4 第 3 条）。
扣底只换牌不换张数，`len(新底牌) == len(旧底牌) == B`（07 §5.3 校验清单）。

本模块只做纯计算：不触库、不读环境变量。
"""

from __future__ import annotations

from game.base import EngineError
from game.cards import RANK_KING, buildDeck, rankLabel

__all__ = [
    "BOTTOM_MIN",
    "POINT_VALUES",
    "bottomScore",
    "bottomSize",
    "buildShuangkouDeck",
    "cardPoints",
    "checkBottom",
    "dealShape",
    "deckCount",
    "isPointCard",
    "pointCards",
    "scoreCardsOf",
]

# 底牌下限（07 §1.1：任何情况下 ≥4 张）
BOTTOM_MIN = 4

# 分值牌（07 §1.1：每副 4 张 5 = 20 分、4 张 10 = 40 分、4 张 K = 40 分，合计 100N）
POINT_VALUES = {5: 5, 10: 10, RANK_KING: 10}


def deckCount(decks: int) -> int:
    """牌数：1 副 52（去王），2 副及以上 54N（07 §1.1）。"""
    count = int(decks)
    if count <= 0:
        raise EngineError("RULE_DECKS_INVALID", "副数必须为正整数")
    return 52 if count == 1 else 54 * count


def buildShuangkouDeck(decks: int) -> list:
    """按副数建牌堆：1 副去王（不可亮王无主），2 副起每副 2 张王。"""
    count = int(decks)
    return buildDeck(count, 0 if count == 1 else 2)


def bottomSize(decks: int, players: int) -> int:
    """底牌张数算法（07 §1.1 定稿）：先向下调，调不到下方才向上调。"""
    count = int(decks)
    seats = int(players)
    if seats <= 0:
        raise EngineError("RULE_PLAYERS_INVALID", "人数必须为正整数")
    total = deckCount(count)
    size = 4 * count
    if size > total:
        raise EngineError("RULE_CONFIG_INVALID", f"{count} 副牌的底牌张数超过总牌数")
    while size >= BOTTOM_MIN and (total - size) % seats != 0:
        size -= 1
    if size < BOTTOM_MIN:
        size = BOTTOM_MIN
        while (total - size) % seats != 0:
            size += 1
            if size >= total:
                raise EngineError(
                    "RULE_CONFIG_INVALID",
                    f"{count} 副 {seats} 人无法均分：底牌张数算不出来",
                )
    if (total - size) % seats != 0 or size < BOTTOM_MIN:
        raise EngineError("RULE_CONFIG_INVALID", "底牌张数与人数不匹配，拒绝开局")
    return size


def checkBottom(decks: int, players: int, forced: int | None = None) -> dict:
    """开局校验（07 §1.1、§5.3）：返回 `{total, bottom, per_hand, jokers, decks}`。

    `forced` 是配置里写死的底牌张数（本项目模板不暴露该键，仅用于拒绝非法快照）：
    写死的张数只要不满足「≥4 且 (牌数 − B) % 人数 == 0」就拒绝开局——
    例如 3 副 4 人强制底 12（150 张分不均）必须被拒。
    """
    count = int(decks)
    seats = int(players)
    if count not in (1, 2, 3, 4):
        raise EngineError("RULE_DECKS_INVALID", "升级(双扣)只支持 1–4 副牌")
    if seats != 4:
        raise EngineError("RULE_PLAYERS_INVALID", "升级(双扣)一期固定 4 人（6 人 3 副未启用）")
    total = deckCount(count)
    size = bottomSize(count, seats)
    if forced is not None:
        value = int(forced)
        if value < BOTTOM_MIN:
            raise EngineError("RULE_CONFIG_INVALID", f"底牌张数不能少于 {BOTTOM_MIN} 张")
        if (total - value) % seats != 0:
            raise EngineError(
                "RULE_CONFIG_INVALID",
                f"{count} 副 {seats} 人配 {value} 张底牌：{total - value} 张无法均分",
            )
        size = value
    return {
        "decks": count,
        "total": total,
        "bottom": size,
        "per_hand": (total - size) // seats,
        "jokers": 0 if count == 1 else 2 * count,
    }


def dealShape(decks: int, players: int = 4, forced: int | None = None) -> dict:
    return checkBottom(decks, players, forced)


def isPointCard(card) -> bool:
    return int(card.rank) in POINT_VALUES


def cardPoints(card) -> int:
    """单张分值：5 → 5，10 / K → 10（07 §1.1）。"""
    return POINT_VALUES.get(int(card.rank), 0)


def pointCards(cards) -> list:
    return [card for card in cards if isPointCard(card)]


def scoreCardsOf(cards) -> list[dict]:
    """按收到的牌列出 5/10/K 分牌（05 §4.5.5）：牌面 + 牌名 + 分值（07 §1.1）。"""
    return [
        {
            "card": card.id,
            "kind": "point",
            "label": rankLabel(card.rank),
            "points": cardPoints(card),
        }
        for card in list(cards or ())
        if isPointCard(card)
    ]


def bottomScore(cards) -> int:
    """底分 = 新底牌里 5/10/K 的分值合计（07 §1.4 第 3 条）。"""
    return sum(cardPoints(card) for card in cards)


def bottomView(cards) -> dict:
    """底牌摘要（展示用，不含牌面）。"""
    return {
        "count": len(list(cards)),
        "score": bottomScore(cards),
        "points": [rankLabel(card.rank) for card in pointCards(cards)],
    }
