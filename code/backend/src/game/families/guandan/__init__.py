"""掼蛋 族插件：把 capability / params / presets / 引擎组装成一份不可变声明。"""

from __future__ import annotations

from game.families.base import FamilyPlugin
from game.families.guandan.capability import (
    CAPABILITY,
    DECK_SET_CODE,
    DISPLAY_NAME,
    ENGINE_CODE,
    ENGINE_IMPLEMENTED,
    FAMILY_CODE,
    MEMO,
    SORT_ORDER,
)
from game.families.guandan.engine import GuandanEngine
from game.families.guandan.params import CONFLICTS, PARAMS
from game.families.guandan.presets import PRESETS

FAMILY = FamilyPlugin(
    family_code=FAMILY_CODE,
    display_name=DISPLAY_NAME,
    engine_code=ENGINE_CODE,
    deck_set_code=DECK_SET_CODE,
    capability=CAPABILITY,
    params=PARAMS,
    presets=PRESETS,
    conflicts=CONFLICTS,
    engine_implemented=ENGINE_IMPLEMENTED,
    engine_factory=GuandanEngine,
    sort_order=SORT_ORDER,
    memo=MEMO,
)
