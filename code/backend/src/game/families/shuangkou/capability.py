"""升级(双扣) 的族能力声明（03 §2.4，冻结：7 个顶层键，全部 snake_case）。

语义全部落在 07 §1：副数与底牌 07 §1.1、级牌与主牌序 07 §1.2、亮主反主与轮庄 07 §1.3、
扣底 07 §1.4、牌型 07 §1.5、跟牌与毙牌 07 §1.6、抓分 07 §1.7、抠底 07 §1.8、
结算升级 07 §1.9、变体 07 §1.10。本文件只声明「有什么」，不实现判定。

`ENGINE_IMPLEMENTED` 是 `ready` 的一半：S10 起置 True（引擎已接入），
`game.start` 据此放行；未接入前为 False 时返回 `RULE_ENGINE_NOT_READY`（03 §2.2、04 §5）。
"""

from __future__ import annotations

from game.families.base import publicParams
from game.families.shuangkou.params import PARAMS

FAMILY_CODE = "shuangkou"
DISPLAY_NAME = "升级(双扣)"
ENGINE_CODE = "shuangkou"
DECK_SET_CODE = "2"
SORT_ORDER = 10
MEMO = "别名：双抠 / 拖拉机 / 80 分；规则见 07 §1"
ENGINE_IMPLEMENTED = True  # S10 接入引擎（trump/bottom/bidding/patterns/follow/trick/settle/session）

DECKS = {"allowed": [1, 2, 3, 4], "default": 2, "jokers": "2N"}
PLAYERS = {"allowed": [4], "default": 4}

# 牌型插件清单（03 §2.4）：requires 声明前提，1 副牌没有对子/拖拉机之外的牌型差异
PATTERNS = [
    {"id": "single", "name": "单张"},
    {"id": "pair", "name": "对子", "requires": {"decks": [2, 3, 4]}},
    {"id": "tractor", "name": "拖拉机", "requires": {"decks": [2, 3, 4]}},
    {"id": "throw", "name": "甩牌"},
]

# 客户端可提交的动作（服务端内部动作不列，03 §5.5）
ACTIONS = ["reveal_trump", "counter_trump", "bury_bottom", "play"]

SWITCHES = [
    "allow_counter",
    "no_trump_enabled",
    "level_as_trump_in_no_trump",
    "sweep_strict",
    "ace_must_win",
]

SCORING = {
    "model": "points_then_level",
    "score_unit": "level",
    "promotion_step": 40,
    "bottom_multiplier": "cardCountX2",
    "bottom_trigger": "defenders_win_last_trick",
    "score_cards": {"5": 5, "10": 10, "K": 10},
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
