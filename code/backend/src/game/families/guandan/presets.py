"""掼蛋 的预置模板（03 §4.3，`groupID=0` / `presetFlag='1'`，只读）。

`pass_ace_requires=not_last`、`anti_tribute_mode=two_big_jokers_total` 是 07 §3.6/§3.7
的定稿口径；切成 `double_down` 只改模板值，代码零改动（03 §9.11）。
"""

from __future__ import annotations

from game.families.base import PresetTemplate

PRESETS = (
    PresetTemplate(
        template_code="guandan_standard",
        template_name="掼蛋·标准",
        description="2 副 108 张，逢人配，单下/双下进贡，过 A 即胜。规则见 07 第 3 章。",
        config={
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
        },
        sort_order=30,
    ),
)
