"""拱猪 的预置模板（03 §4.2，`groupID=0` / `presetFlag='1'`，只读）。

`config` 与 03 §4.2 逐字一致；`reveal_rate_mode` 保持定稿口径 `standard`
（`flat4`/`square` 只为对齐其他平台，预置不启用，03 §2.5）。
"""

from __future__ import annotations

from game.families.base import PresetTemplate

PRESETS = (
    PresetTemplate(
        template_code="gongzhu_2deck_1000",
        template_name="拱猪·两副 1000 分",
        description="2 副 104 张去王，各自为战，任一家累计分达正负 1000 分结束。规则见 07 第 2 章。",
        config={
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
        },
        sort_order=20,
    ),
)
