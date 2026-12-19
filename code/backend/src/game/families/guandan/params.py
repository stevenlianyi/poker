"""掼蛋 的参数 schema 与跨字段冲突（03 §2.6、§3.1；语义见 07 §3）。

`straight_min_length` 固定在 `scoring` 里而不是参数（03 §2.6）；竞技规则下顺子恰好
5 张，判定与枚举均以 `patterns.MIN_STRAIGHT` 为准，防止出现「4 张顺子」或长顺子。
副数与出牌限时为 room-scope，可在开桌时覆盖；掼蛋副数白名单仅 2。
`pass_ace_requires=double_down` 是 07 §3.7 的开关值，默认不启用（默认 `not_last`）。
"""

from __future__ import annotations

PARAMS = (
    {
        "key": "decks",
        "type": "int",
        "default": 2,
        "allowed": [2],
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
        "key": "level_start",
        "type": "int",
        "default": 2,
        "min": 2,
        "max": 14,
        "label": "起始级牌",
        "scope": "template",
    },
    {
        "key": "ace_must_play",
        "type": "bool",
        "default": True,
        "label": "A必打",
        "scope": "template",
    },
    {
        "key": "pass_ace_requires",
        "type": "string",
        "default": "not_last",
        "allowed": ["not_last", "double_down"],
        "label": "过A门槛",
        "scope": "template",
    },
    {
        "key": "reset_after_three_ace_fail",
        "type": "bool",
        "default": True,
        "label": "三次打A不过退回2",
        "scope": "template",
    },
    {
        "key": "streak_bonus",
        "type": "bool",
        "default": False,
        "label": "连游奖励",
        "scope": "template",
    },
    {
        "key": "anti_tribute_mode",
        "type": "string",
        "default": "two_big_jokers_total",
        "allowed": ["two_big_jokers_total", "same_player_two_big_jokers"],
        "label": "抗贡判定",
        "scope": "template",
    },
    {
        "key": "report_threshold",
        "type": "int",
        "default": 10,
        "allowed": [6, 10],
        "label": "报牌阈值",
        "scope": "template",
    },
    {
        "key": "return_max",
        "type": "int",
        "default": 10,
        "allowed": [10],
        "label": "还贡点数上限",
        "scope": "template",
    },
    {
        "key": "return_restriction",
        "type": "string",
        "default": "any_under_10",
        "allowed": ["any_under_10", "no_level_card"],
        "label": "还贡限制",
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

# 「三次打A不过退回2」以「A 必打」为前提（07 §3.7）；不打 A 就没有退回 2 的触发点。
CONFLICTS = (
    {
        "when": {"reset_after_three_ace_fail": True},
        "requires": {"ace_must_play": True},
        "key": "reset_after_three_ace_fail",
        "message": "关闭「A必打」时，不能启用「三次打A不过退回2」",
    },
)
