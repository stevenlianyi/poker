"""拱猪测试公共夹具：造牌、造亮牌状态、造引擎（S8）。

所有用例只依赖 `game/` 目录：不连库、不读环境变量、不碰时钟。
"""

from __future__ import annotations

from game.base import EngineContext
from game.cards import buildDeck, indexByID
from game.families.gongzhu.engine import GongzhuEngine
from game.families.gongzhu.reveal import REVEAL_BRIGHT, REVEAL_DIM, REVEAL_NONE, isRevealable

# 03 §4.2 的预置模板参数（拱猪·两副 1000 分）
GONGZHU_PARAMS = {
    "decks": 2,
    "players": 4,
    "allow_dim_reveal": True,
    "allow_no_reveal": True,
    "target_score": 1000,
    "round_limit": 0,
    "team_mode": "solo",
    "reveal_rate_mode": "standard",
    "pair_vs_non_pair_mode": "diamondStrong",
    "color_restricted_discard": False,
    "turn_timeout": {"enabled": False, "seconds": 0},
}


def paramsOf(**overrides) -> dict:
    merged = dict(GONGZHU_PARAMS)
    merged.update(overrides)
    return merged


def snapshotOf(**overrides) -> dict:
    """规则快照（03 §6.1）：五键齐全，`params` 为补齐后的完整对象。"""
    return {
        "snapshotVersion": 1,
        "ruleFamilyCode": "gongzhu",
        "templateID": 1,
        "params": paramsOf(**overrides),
        "frozenAt": "20261212193000",
    }


def engineOf(seed: int = 42, **overrides) -> GongzhuEngine:
    return GongzhuEngine.from_snapshot(
        EngineContext(rule_snapshot=snapshotOf(**overrides), seed=seed, seats=())
    )


def deckCards(decks: int = 2) -> list:
    return buildDeck(decks)


def cardMap(decks: int = 2) -> dict:
    return indexByID(buildDeck(decks))


def cards(*ids: str, decks: int = 2) -> list:
    """按实例 ID 取牌（`cards("SQ#0", "H2#1")`）。"""
    table = cardMap(decks)
    result = []
    for cardID in ids:
        if cardID not in table:
            raise KeyError(f"牌 {cardID} 不在 {decks} 副牌堆里")
        result.append(table[cardID])
    return result


def statesOf(cardsList, state: str = REVEAL_NONE) -> dict:
    """把一批牌的亮牌状态统一置为 `state`（只保留可亮牌）。"""
    return {card.id: state for card in cardsList if isRevealable(card)}


def mergedStates(*pairs) -> dict:
    """`mergedStates((cardsA, "dim"), (cardsB, "bright"))` → 合并状态表。"""
    merged: dict = {}
    for cardsList, state in pairs:
        merged.update(statesOf(cardsList, state))
    return merged


def allStates(decks: int = 2, state: str = REVEAL_NONE) -> dict:
    return statesOf(deckCards(decks), state)


__all__ = [
    "GONGZHU_PARAMS",
    "REVEAL_BRIGHT",
    "REVEAL_DIM",
    "REVEAL_NONE",
    "allStates",
    "cardMap",
    "cards",
    "deckCards",
    "engineOf",
    "mergedStates",
    "paramsOf",
    "snapshotOf",
    "statesOf",
]
