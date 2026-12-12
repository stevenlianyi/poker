"""规则族注册表：`ruleFamilyCode` → 族插件（03 §2.2、§9）。

职责：
1. 登记三族插件（capability + 参数 schema + 预置模板 + 冲突声明）；
2. **导入期自检**：capability 7 键齐全、`params`/`switches` 双向一致、
   默认值类型与范围合法、预置模板能通过同一套校验（03 §2.2 六项）；
3. 给 `processor/ruleService.py` 提供 `ready`（引擎实现 + 自检全绿）。

纪律：
  - 自检不过即抛 `FamilyRegistryError`，进程启动失败——capability 是代码资产，
    带病上线比启动失败更贵（03 §2.2「失败即进程启动失败」）；
  - `ready` 不是数据库列（02 §3.5）：引擎未接入的族（S8/S10/S11 之前）为 false，
    可列族、可列模板，但 `game.start` 拒绝；
  - 本模块只做静态注册与纯计算：不触库、不读环境变量。
"""

from __future__ import annotations

import logging

from game.families import base
from game.families.gongzhu import FAMILY as GONGZHU
from game.families.guandan import FAMILY as GUANDAN
from game.families.shuangkou import FAMILY as SHUANGKOU

__all__ = [
    "FamilyRegistryError",
    "capabilityIssues",
    "capabilityOf",
    "codes",
    "engineFactory",
    "get",
    "isReady",
    "listFamilies",
    "list_families",
    "register",
    "require",
]

logger = logging.getLogger("poker.families")

_REGISTRY: dict[str, base.FamilyPlugin] = {}

# 内置族（顺序即注册顺序；对外顺序按 sort_order 排序）
BUILTIN_FAMILIES = (SHUANGKOU, GONGZHU, GUANDAN)


class FamilyRegistryError(Exception):
    """族注册表错误：`RULE_FAMILY_NOT_FOUND`（未知族）或 `RULE_CAPABILITY_INVALID`（声明不合法）。"""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def register(family: base.FamilyPlugin) -> base.FamilyPlugin:
    """登记族插件并跑导入期自检；不通过抛 `RULE_CAPABILITY_INVALID`（启动失败）。"""
    issues = _checkPlugin(family)
    if issues:
        raise FamilyRegistryError(
            "RULE_CAPABILITY_INVALID",
            f"{family.family_code} 能力声明不合法：" + "；".join(issues),
        )
    _REGISTRY[family.family_code] = family
    logger.info(
        "规则族已注册 %s(%s)：decks=%s players=%s patterns=%s ready=%s",
        family.family_code,
        family.display_name,
        family.capability.get("decks", {}).get("allowed"),
        family.capability.get("players", {}).get("allowed"),
        len(family.capability.get("patterns") or []),
        family.ready,
    )
    return family


def get(family_code: str) -> base.FamilyPlugin | None:
    return _REGISTRY.get((family_code or "").strip())


def require(family_code: str) -> base.FamilyPlugin:
    plugin = get(family_code)
    if plugin is None:
        raise FamilyRegistryError("RULE_FAMILY_NOT_FOUND", "玩法族不存在")
    return plugin


def listFamilies() -> list[base.FamilyPlugin]:
    """按 `sort_order` 升序（03 §2.1：10 → 20 → 30），同序按族标识。"""
    return sorted(_REGISTRY.values(), key=lambda item: (item.sort_order, item.family_code))


# 任务书（03 §2.2）里的名字；项目其余代码用 camelCase，故保留同义别名
list_families = listFamilies


def codes() -> list[str]:
    return [item.family_code for item in listFamilies()]


def capabilityOf(family_code: str) -> dict:
    plugin = get(family_code)
    return dict(plugin.capability) if plugin else {}


def engineFactory(family_code: str):
    """族的引擎类（03 §2.2 `EngineFactory`）：未接入返回 None。

    `realtime` 只调这里取引擎，**不得**按族名写分支（03 §7 红线）：
    族差异全部落在插件声明里。
    """
    plugin = get(family_code)
    return plugin.engine_factory if plugin else None


def capabilityIssues(family_code: str, capability: dict | None = None) -> list[str]:
    """自检 capability（03 §2.2）：不传 `capability` 时检查注册表里的那份。

    传数据库里的 `capabilityJson` 时用于「库里被改坏也不放行」的判定（03 §6.2 第 6 条）。
    """
    plugin = get(family_code)
    if plugin is None:
        return ["引擎未注册"]
    if capability is None:
        return _checkPlugin(plugin)
    return base.checkCapability(capability, plugin.params)


def _checkPlugin(plugin: base.FamilyPlugin) -> list[str]:
    """族插件的完整自检：capability 7 键 + 参数/开关一致 + 预置模板可解析。"""
    issues = base.checkCapability(plugin.capability, plugin.params)
    issues.extend(base.checkPresetConfigs(plugin.presets, plugin.params, plugin.conflicts))
    return issues


def isReady(family_code: str, capability: dict | None = None) -> tuple[bool, list[str]]:
    """族是否可开桌：引擎已实现 + 自检全绿（+ 传入的 capability 与声明一致）。"""
    plugin = get(family_code)
    if plugin is None:
        return False, ["引擎未注册"]
    issues = capabilityIssues(family_code, capability) if capability else list(plugin.issues)
    if not plugin.engine_implemented:
        issues.append("玩法引擎未实现（S8/S10/S11 接入）")
    return (not issues), issues


for _family in BUILTIN_FAMILIES:
    register(_family)
del _family
