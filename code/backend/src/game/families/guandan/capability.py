"""掼蛋 的族能力声明（03 §2.6，冻结：7 个顶层键，全部 snake_case）。

语义见 07 §3：牌具 07 §3.2、牌型 07 §3.3、大小与压制 07 §3.4、逢人配 07 §3.5、
贡牌 07 §3.6、升级与过 A 07 §3.7、变体开关 07 §3.9。

2 副 108 张固定：`decks.allowed` 只有 `[2]`，模板里写 1/3/4 即 `RULE_DECKS_INVALID`。
"""

from __future__ import annotations

from game.families.base import publicParams
from game.families.guandan.params import PARAMS

FAMILY_CODE = "guandan"
DISPLAY_NAME = "掼蛋"
ENGINE_CODE = "guandan"
DECK_SET_CODE = "2"
SORT_ORDER = 30
MEMO = "2 副 108 张固定；规则见 07 §3"
ENGINE_IMPLEMENTED = True  # S11 接入引擎（game/families/guandan/engine.py）

DECKS = {"allowed": [2], "default": 2, "jokers": "2N"}
PLAYERS = {"allowed": [4], "default": 4}

# 12 种牌型（07 §3.3）
PATTERNS = [
    {"id": "single", "name": "单张"},
    {"id": "pair", "name": "对子"},
    {"id": "triple", "name": "三同张"},
    {"id": "triple_with_one", "name": "三带一"},
    {"id": "triple_with_pair", "name": "三带二"},
    {"id": "four_with_two", "name": "四带二"},
    {"id": "straight", "name": "顺子"},
    {"id": "straight_flush", "name": "同花顺"},
    {"id": "consecutive_pairs", "name": "连对"},
    {"id": "steel_plate", "name": "钢板"},
    {"id": "bomb", "name": "炸弹"},
    {"id": "joker_bomb", "name": "天王炸"},
]

ACTIONS = ["tribute", "return_tribute", "play", "pass"]

SWITCHES = ["ace_must_play", "reset_after_three_ace_fail", "streak_bonus"]

SCORING = {
    "model": "rank_then_level",
    "score_unit": "level",
    "straight_min_length": 5,
    "bomb_levels": [
        "bomb4",
        "bomb5",
        "straight_flush",
        "bomb6",
        "bomb7",
        "bomb8",
        "joker_bomb",
    ],
}

CAPABILITY = {
    "decks": DECKS,
    "players": PLAYERS,
    "patterns": PATTERNS,
    "actions": ACTIONS,
    "params": publicParams(PARAMS),
    "switches": SWITCHES,
    "scoring": SCORING,
}
