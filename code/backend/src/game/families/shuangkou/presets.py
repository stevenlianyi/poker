"""升级(双扣) 的预置模板（03 §4.1，`groupID=0` / `presetFlag='1'`，只读）。

`config` 与 03 §4.1 逐字一致，`tools/seedPresets.py` 直接取本文件灌库，
因此「代码里的预置」与「库里的预置」不会漂移（03 §2.2 第 6 项）。
"""

from __future__ import annotations

from game.families.base import PresetTemplate

PRESETS = (
    PresetTemplate(
        template_code="shuangkou_standard",
        template_name="升级(双扣)·标准 2 副",
        description="2 副 108 张，底牌 8 张，抠底按张数 ×2，先过 A 者胜。规则见 07 第 1 章。",
        config={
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
        },
        sort_order=10,
    ),
)
