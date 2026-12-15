"""升级(双扣) 测试公共夹具：造牌、造主牌上下文、造引擎（S10）。

所有用例只依赖 `game/` 目录：不连库、不读环境变量、不碰时钟。
"""

from __future__ import annotations

from game.base import EngineContext
from game.cards import buildDeck, indexByID
from game.families.shuangkou.engine import ShuangkouEngine
from game.families.shuangkou.trump import TrumpContext

# 03 §2.4 的预置模板参数（升级(双扣)·标准 2 副）
SHUANGKOU_PARAMS = {
    "decks": 2,
    "players": 4,
    "level_start": 2,
    "allow_counter": True,
    "no_trump_enabled": True,
    "level_as_trump_in_no_trump": False,
    "sweep_strict": True,
    "max_consecutive_dealer": 0,
    "ace_must_win": True,
    "turn_timeout": {"enabled": False, "seconds": 0},
}


def paramsOf(**overrides) -> dict:
    merged = dict(SHUANGKOU_PARAMS)
    merged.update(overrides)
    return merged


def snapshotOf(**overrides) -> dict:
    """规则快照（03 §6.1）：五键齐全，`params` 为补齐后的完整对象。"""
    return {
        "snapshotVersion": 1,
        "ruleFamilyCode": "shuangkou",
        "templateID": 1,
        "templateName": "升级(双扣)·标准 2 副",
        "params": paramsOf(**overrides),
        "frozenAt": "20261212193000",
    }


def engineOf(seed: int = 42, **overrides) -> ShuangkouEngine:
    return ShuangkouEngine.from_snapshot(
        EngineContext(rule_snapshot=snapshotOf(**overrides), seed=seed, seats=())
    )


def deckCards(decks: int = 2) -> list:
    return buildDeck(decks, 0 if decks == 1 else 2)


def cardMap(decks: int = 2) -> dict:
    return indexByID(deckCards(decks))


def cards(*ids: str, decks: int = 2) -> list:
    """按实例 ID 取牌（`cards("S7#0", "S7#1")`）。"""
    table = cardMap(decks)
    result = []
    for cardID in ids:
        if cardID not in table:
            raise KeyError(f"牌 {cardID} 不在 {decks} 副牌堆里")
        result.append(table[cardID])
    return result


def trumpOf(level: int = 7, suit: str | None = "S", levelAsTrump: bool = False,
            decks: int = 2) -> TrumpContext:
    return TrumpContext(level, suit, levelAsTrump=levelAsTrump, decks=decks)


def keys(cardList) -> list[str]:
    """牌键列表（断言用，不含副号）。"""
    return [card.key for card in cardList]


# ---------------------------------------------------------------- 自动打一局


def autoPlayRound(engine, maxSteps: int = 6000) -> list[dict]:
    """用「第一条合法动作」把当前一局推到底，返回产生的全部事件。

    只做测试驱动：亮主取第一个真亮法（没有就放弃），扣底丢分值最小的一批，
    出牌永远取 `legal_actions` 的第一条（服务端枚举已按牌力升序）。
    """
    from game.families.shuangkou.bottom import cardPoints
    from game.families.shuangkou.engine import PHASE_BID, PHASE_BOTTOM, PHASE_PLAY

    events: list[dict] = []
    steps = 0
    while engine.phase in (PHASE_BID, PHASE_BOTTOM, PHASE_PLAY):
        steps += 1
        if steps > maxSteps:
            raise AssertionError("自动出牌没有收敛")
        if engine.phase == PHASE_BID:
            # 四家同时竞拍：每步给一个未提交座位提交（按座位序），四家提交即关窗
            seat = engine.round.bidding.pendingSeats()[0]
            options = engine.legal_actions(seat)["actions"]
            pick = next((item for item in options if item["cards"]), options[-1])
            events.extend(engine.apply(seat, {"action": pick["action"], "cards": pick["cards"]}))
        elif engine.phase == PHASE_BOTTOM:
            seat = engine.currentTurn()
            size = engine.round.bottom_size
            hand = sorted(engine.round.hands[seat], key=lambda card: (cardPoints(card), card.id))
            events.extend(
                engine.apply(seat, {"action": "bury_bottom", "cards": [card.id for card in hand[:size]]})
            )
        else:
            seat = engine.currentTurn()
            options = engine.legal_actions(seat)["actions"]
            events.extend(engine.apply(seat, {"action": "play", "cards": options[0]["cards"]}))
    return events
