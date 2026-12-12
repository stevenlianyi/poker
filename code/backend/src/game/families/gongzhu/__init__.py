"""拱猪 族插件：把 capability / params / presets 组装成一份不可变声明。"""

from __future__ import annotations

from game.families.base import FamilyPlugin
from game.families.gongzhu.capability import (
    CAPABILITY,
    DECK_SET_CODE,
    DISPLAY_NAME,
    ENGINE_CODE,
    ENGINE_IMPLEMENTED,
    FAMILY_CODE,
    MEMO,
    SORT_ORDER,
)
from game.families.gongzhu.engine import GongzhuEngine
from game.families.gongzhu.params import CONFLICTS, PARAMS
from game.families.gongzhu.presets import PRESETS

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
    engine_factory=GongzhuEngine,
    sort_order=SORT_ORDER,
    memo=MEMO,
)
