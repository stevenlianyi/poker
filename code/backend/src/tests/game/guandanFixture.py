"""掼蛋测试公共夹具：造牌、造引擎、注入手牌、自动打一局（S11）。

所有用例只依赖 `game/` 目录：不连库、不读环境变量、不碰时钟。
"""

from __future__ import annotations

from game.base import EngineContext
from game.cards import buildDeck, indexByID
from game.families.guandan.engine import GuandanEngine, PHASE_PLAY

# 03 §2.4 的预置模板参数（掼蛋·标准）
GUANDAN_PARAMS = {
    "decks": 2,
    "players": 4,
    "level_start": 2,
    "ace_must_play": True,
    "pass_ace_requires": "not_last",
    "reset_after_three_ace_fail": True,
    "streak_bonus": False,
    "anti_tribute_mode": "two_big_jokers_total",
    "report_threshold": 10,
    "return_max": 10,
    "return_restriction": "any_under_10",
    "turn_timeout": {"enabled": False, "seconds": 0},
}


def paramsOf(**overrides) -> dict:
    merged = dict(GUANDAN_PARAMS)
    merged.update(overrides)
    return merged


def snapshotOf(**overrides) -> dict:
    """规则快照（03 §6.1）：五键齐全，`params` 为补齐后的完整对象。"""
    return {
        "snapshotVersion": 1,
        "ruleFamilyCode": "guandan",
        "templateID": 1,
        "templateName": "掼蛋·标准",
        "params": paramsOf(**overrides),
        "frozenAt": "20261213090000",
    }


def engineOf(seed: int = 20261213, **overrides) -> GuandanEngine:
    return GuandanEngine.from_snapshot(
        EngineContext(rule_snapshot=snapshotOf(**overrides), seed=seed, seats=())
    )


def cardMap(decks: int = 2) -> dict:
    return indexByID(buildDeck(decks, 2))


def cards(*ids: str, decks: int = 2) -> list:
    """按实例 ID 取牌（`cards("S7#0", "S7#1")`）。"""
    table = cardMap(decks)
    result = []
    for cardID in ids:
        if cardID not in table:
            raise KeyError(f"牌 {cardID} 不在 {decks} 副牌堆里")
        result.append(table[cardID])
    return result


def prepare(engine: GuandanEngine, hands, turn: int = 0, level: int | None = None) -> None:
    """把引擎推到可控的出牌局面（测试专用：直接改写内存手牌）。"""
    rnd = engine.round
    assert rnd is not None
    rnd.hands = [list(hand) for hand in hands]
    rnd.turn = int(turn)
    rnd.first_lead = int(turn)
    rnd.lead_seat = None
    rnd.lead_cards = []
    rnd.lead_pattern = None
    rnd.plays = []
    rnd.passed = set()
    rnd.awaiting = set()
    rnd.ranks = []
    rnd.last_play = None
    rnd.tribute = None
    engine.phase = PHASE_PLAY
    rnd.phase = PHASE_PLAY
    if level is not None:
        rnd.level = int(level)


def autoPlayRound(engine: GuandanEngine, maxSteps: int = 4000) -> list[dict]:
    """用「第一条可出的合法动作」把当前一局推到底（无牌可压时才过）。"""
    from game.families.guandan.engine import PHASE_TRIBUTE

    events: list[dict] = []
    steps = 0
    while engine.phase in (PHASE_PLAY, PHASE_TRIBUTE):
        steps += 1
        if steps > maxSteps:
            raise AssertionError("自动出牌没有收敛")
        seat = engine.currentTurn()
        actions = engine.legal_actions(seat)["actions"]
        pick = next((item for item in actions if item["action"] == "play"), None)
        if pick is None:
            pick = next(
                (
                    item
                    for item in actions
                    if item["action"] in ("pass", "tribute", "return_tribute")
                ),
                None,
            )
        if pick is None:
            raise AssertionError(f"座位 {seat} 没有合法动作（phase={engine.phase}）")
        events.extend(
            engine.apply(seat, {"action": pick["action"], "cards": pick.get("cards") or []})
        )
    return events
