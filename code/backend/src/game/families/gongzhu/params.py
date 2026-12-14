"""拱猪 的参数 schema 与跨字段冲突（03 §2.5、§3.1；语义见 07 §2）。

`scope`/`allowed`/`min`/`max` 口径同升级(双扣)的 `params.py`；副数与出牌限时可在开桌时覆盖。
`pair_vs_non_pair_mode` 的 `allowed` 只有 `diamondStrong`：`diamondWeak` 已在
07 §2.6 明确废弃，写进模板即 `RULE_PARAM_VALUE_INVALID`（03 §2.5）。
"""

from __future__ import annotations

PARAMS = (
    {
        "key": "decks",
        "type": "int",
        "default": 1,
        "allowed": [1, 2],
        "label": "副数",
        "scope": "room",
    },
    {
        "key": "players",
        "type": "int",
        "default": 4,
        "allowed": [4],
        "label": "人数",
        "scope": "template",
    },
    {
        "key": "allow_dim_reveal",
        "type": "bool",
        "default": True,
        "label": "允许暗亮",
        "scope": "template",
    },
    {
        # I2：显式「不亮牌」（07 §2.5）。与 allow_dim_reveal 正交——两者可任意组合
        # （都开 / 只暗亮 / 只不亮 / 都关），不构成互斥，因此不进 CONFLICTS。
        "key": "allow_no_reveal",
        "type": "bool",
        "default": True,
        "label": "允许不亮牌",
        "scope": "template",
    },
    {
        "key": "target_score",
        "type": "int",
        "default": 1000,
        "allowed": [300, 500, 1000, 0],
        "label": "全场目标分 0为无上限",
        "scope": "template",
    },
    {
        "key": "round_limit",
        "type": "int",
        "default": 0,
        "allowed": [0, 4, 8, 16],
        "label": "局数上限 0为不限",
        "scope": "template",
    },
    {
        "key": "team_mode",
        "type": "string",
        "default": "solo",
        "allowed": ["solo", "partner", "pig_sheep"],
        "label": "阵营模式",
        "scope": "template",
    },
    {
        "key": "reveal_rate_mode",
        "type": "string",
        "default": "standard",
        "allowed": ["standard", "flat4", "square"],
        "label": "亮牌倍率口径",
        "scope": "template",
    },
    {
        "key": "pair_vs_non_pair_mode",
        "type": "string",
        "default": "diamondStrong",
        "allowed": ["diamondStrong"],
        "label": "对子与非对比较口径",
        "scope": "template",
    },
    {
        "key": "color_restricted_discard",
        "type": "bool",
        "default": False,
        "label": "垫牌红黑限制",
        "scope": "template",
    },
    {
        "key": "turn_timeout",
        "type": "object",
        "default": {"enabled": False, "seconds": 0},
        "label": "出牌限时",
        "scope": "room",
    },
)

# 猪羊一家按抓到的猪/羊自动分队，07 §2.9 明确「禁止明牌」，与允许暗亮互斥。
# `allow_no_reveal`（I2）与 `allow_dim_reveal` 无互斥关系，故不在此登记。
CONFLICTS = (
    {
        "when": {"team_mode": "pig_sheep"},
        "requires": {"allow_dim_reveal": False},
        "key": "team_mode",
        "message": "「猪羊一家」禁止明牌，必须先关闭「允许暗亮」",
    },
)
