"""拱猪 的族能力声明（03 §2.5，冻结：7 个顶层键，全部 snake_case）。

语义见 07 §2：牌具 07 §2.2、分值表 07 §2.3、亮牌 07 §2.5、出牌跟牌 07 §2.6、
计分 07 §2.8、变体开关 07 §2.9、开桌参数 07 §2.11。

「除羊全明」「分牌全亮」（07 §2.5 变体）一期不开放，因此 switches 只有
`allow_dim_reveal`、`allow_no_reveal`（I2：显式「不亮牌」出口）与
`color_restricted_discard` 三个（03 §2.5）。
"""

from __future__ import annotations

from game.families.base import publicParams
from game.families.gongzhu.params import PARAMS

FAMILY_CODE = "gongzhu"
DISPLAY_NAME = "拱猪"
ENGINE_CODE = "gongzhu"
DECK_SET_CODE = "2"
SORT_ORDER = 20
MEMO = "一副/两副；规则见 07 §2"
ENGINE_IMPLEMENTED = True  # S8 接入引擎（game/families/gongzhu/engine.py）

DECKS = {"allowed": [1, 2], "default": 1, "jokers": "0"}
PLAYERS = {"allowed": [4], "default": 4}

# 两副牌才有对子（07 §2.6「两副牌（关键差异）」）
PATTERNS = [
    {"id": "single", "name": "单张"},
    {"id": "pair", "name": "对子", "requires": {"decks": [2]}},
]

ACTIONS = ["reveal", "reveal_skip", "play"]

SWITCHES = ["allow_dim_reveal", "allow_no_reveal", "color_restricted_discard"]

SCORING = {
    "model": "penalty_accumulate",
    "score_unit": "point",
    "zero_sum": False,
    "reveal_weight": {"none": 1, "dim": 2, "bright": 4},
    "slam_flip": True,
    "all_red_flip": True,
    "transformer_blank_squeeze_base": 25,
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
