"""规则族插件的静态结构与 capability 自检（03 §2、§2.3、§9）。

本模块只做声明与纯计算：不触库、不读环境变量、不 import config/settings/processor。
族差异（牌堆、人数、牌型、动作、参数、开关、计分）全部由这里的声明表达，
`processor/ruleService.py` 与路由层不得出现 `if family == "..."`（03 §7）。

三层约束在本模块的落点：
  1. 模板里写不进族能力之外的键 —— `validateValues()` 的未知键分支；
  2. 模板里改不了族语义 —— `checkCapability()` 只认代码里的声明；
  3. 快照生成后不可变 —— 与声明无关，由 `processor/ruleService.buildSnapshot()` 保证。

`turn_timeout` 是唯一允许的 object 参数（03 §3.1 第 1 条）：`enabled=false` 时不校验
`seconds`，`enabled=true` 时只接受 10–120 秒（07 §0.5）。阈值在此定义而不是从
`config/basicSettings.py` 取，是为了让 `game/` 目录保持「无环境依赖」。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

__all__ = [
    "CAPABILITY_KEYS",
    "PARAM_SCOPES",
    "PARAM_TYPES",
    "TURN_TIMEOUT_KEY",
    "TURN_TIMEOUT_MAX_SECONDS",
    "TURN_TIMEOUT_MIN_SECONDS",
    "FamilyPlugin",
    "PresetTemplate",
    "checkCapability",
    "checkConflicts",
    "checkPresetConfigs",
    "mergeDefaults",
    "paramDefaults",
    "publicParams",
    "turnTimeoutIssue",
    "validateValues",
]

# capability 顶层 7 键（03 §2.3，冻结：缺一即 RULE_CAPABILITY_INVALID）
CAPABILITY_KEYS = ("decks", "players", "patterns", "actions", "params", "switches", "scoring")

# 参数类型（03 §3.1 第 3 条）
PARAM_TYPES = ("int", "bool", "string", "object")

# 参数作用域：template=只由模板决定；room=开桌/开局可覆盖（副数、出牌限时）
PARAM_SCOPES = ("template", "room")

TURN_TIMEOUT_KEY = "turn_timeout"
TURN_TIMEOUT_MIN_SECONDS = 10
TURN_TIMEOUT_MAX_SECONDS = 120

_SNAKE_CASE = re.compile(r"^[a-z][a-z0-9_]*$")
_PARAM_SPEC_KEYS = ("key", "type", "default", "allowed", "min", "max", "label", "scope")


@dataclass(frozen=True)
class PresetTemplate:
    """族内预置模板（`groupID=0` / `presetFlag='1'`，只读；03 §4）。"""

    template_code: str
    template_name: str
    description: str
    config: dict
    sort_order: int = 0


@dataclass(frozen=True)
class FamilyPlugin:
    """一个玩法族的全部静态声明（注册表里的一份不可变插件）。

    `capability` 是 03 §2 的 7 键声明（落 `pk_rule_family.capabilityJson`）；
    `params` 是带 `scope` 的内部 schema，`capability.params` 由它派生（去掉 scope）。
    `ready` 不是数据库列（02 §3.5）：引擎实现 + 自检全绿才算 true。
    """

    family_code: str
    display_name: str
    engine_code: str
    deck_set_code: str
    capability: dict
    params: tuple[dict, ...] = field(default_factory=tuple)
    presets: tuple[PresetTemplate, ...] = field(default_factory=tuple)
    conflicts: tuple[dict, ...] = field(default_factory=tuple)
    engine_implemented: bool = False
    engine_factory: object | None = None
    sort_order: int = 0
    memo: str = ""
    issues: tuple[str, ...] = ()

    @property
    def ready(self) -> bool:
        """可开桌判定（04 §5 的 `families[].ready`）：自检全绿且引擎已实现。"""
        return self.engine_implemented and not self.issues

    def paramSpec(self, key: str) -> dict | None:
        for item in self.params:
            if item.get("key") == key:
                return item
        return None


# ---------------------------------------------------------------- 参数


def publicParams(params) -> list[dict]:
    """内部 schema → capability.params：去掉 `scope`，保持 03 §2.3 的 7 个元素键。"""
    return [{key: value for key, value in item.items() if key != "scope"} for item in params]


def paramDefaults(params) -> dict:
    """默认值表（深拷贝，避免调用方改到声明里的可变默认值）。"""
    return {item["key"]: _copyValue(item.get("default")) for item in params}


def mergeDefaults(params, values: dict | None = None) -> dict:
    """模板值 + 默认值补齐（03 §3.1 第 2 条：少一个按默认值补齐）。"""
    merged = paramDefaults(params)
    for key, value in (values or {}).items():
        merged[key] = _copyValue(value)
    return merged


def _copyValue(value):
    if isinstance(value, dict):
        return {key: _copyValue(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_copyValue(item) for item in value]
    return value


def _label(spec: dict) -> str:
    return str(spec.get("label") or spec.get("key") or "")


def turnTimeoutIssue(value) -> str:
    """出牌限时校验（07 §0.5）：通过返回 ""，不通过返回中文原因。

    `enabled=false` 时不校验、不取用 `seconds`；`enabled=true` 时只接受 10–120 秒，
    且不允许用 0/null/-1 表示「开启」。
    """
    if not isinstance(value, dict):
        return "出牌限时必须是 {enabled, seconds} 对象"
    extra = sorted(set(value) - {"enabled", "seconds"})
    if extra:
        return "出牌限时只支持 enabled 与 seconds，多出：" + ", ".join(extra)
    enabled = value.get("enabled", False)
    if not isinstance(enabled, bool):
        return "出牌限时的 enabled 只能是 true/false"
    if not enabled:
        return ""
    seconds = value.get("seconds")
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        return f"开启限时后 seconds 必须是整数（{TURN_TIMEOUT_MIN_SECONDS}–{TURN_TIMEOUT_MAX_SECONDS}）"
    if seconds < TURN_TIMEOUT_MIN_SECONDS or seconds > TURN_TIMEOUT_MAX_SECONDS:
        return (
            f"出牌限时必须在 {TURN_TIMEOUT_MIN_SECONDS}–{TURN_TIMEOUT_MAX_SECONDS} 秒之间"
        )
    return ""


def _valueIssue(spec: dict, value) -> tuple[str, str] | None:
    """单值校验：返回 (错误码, 中文原因)，通过返回 None。

    错误码取 04 §10.1 的冻结集合：`decks`/`players` 越界各有专属码，
    其余越界与类型错统一 `RULE_PARAM_VALUE_INVALID`，限时单独 `RULE_TURN_TIMEOUT_INVALID`。
    """
    key = str(spec.get("key") or "")
    typeName = str(spec.get("type") or "")
    label = _label(spec)

    if typeName == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            return ("RULE_PARAM_VALUE_INVALID", f"「{label}」必须是整数")
    elif typeName == "bool":
        if not isinstance(value, bool):
            return ("RULE_PARAM_VALUE_INVALID", f"「{label}」只能是 true/false")
    elif typeName == "string":
        if not isinstance(value, str):
            return ("RULE_PARAM_VALUE_INVALID", f"「{label}」必须是字符串")
    elif typeName == "object":
        if not isinstance(value, dict):
            return ("RULE_PARAM_VALUE_INVALID", f"「{label}」必须是对象")
        if key == TURN_TIMEOUT_KEY:
            reason = turnTimeoutIssue(value)
            if reason:
                return ("RULE_TURN_TIMEOUT_INVALID", reason)
            return None

    allowed = spec.get("allowed")
    if isinstance(allowed, list) and allowed:
        if value not in allowed:
            if key == "decks":
                return ("RULE_DECKS_INVALID", f"副数只支持 {_formatAllowed(allowed)}")
            if key == "players":
                return ("RULE_PLAYERS_INVALID", f"人数只支持 {_formatAllowed(allowed)}")
            return (
                "RULE_PARAM_VALUE_INVALID",
                f"「{label}」只支持 {_formatAllowed(allowed)}",
            )

    if isinstance(value, int) and not isinstance(value, bool):
        low = spec.get("min")
        high = spec.get("max")
        if isinstance(low, int) and value < low:
            return ("RULE_PARAM_VALUE_INVALID", f"「{label}」不能小于 {low}")
        if isinstance(high, int) and value > high:
            return ("RULE_PARAM_VALUE_INVALID", f"「{label}」不能大于 {high}")
    return None


def _formatAllowed(allowed: list) -> str:
    return " / ".join(str(item) for item in allowed)


def validateValues(params, values: dict) -> list[dict]:
    """逐项校验模板/快照参数，返回问题清单（空 = 通过）。

    每项形如 `{"key", "code", "reason"}`：`code` 取 04 §10.1 的冻结错误码，
    `reason` 直接面向用户（含字段中文名与合法值域）。缺省的键按默认值补齐，
    由调用方先 `mergeDefaults()`；这里只校验「给了的值」。
    """
    issues: list[dict] = []
    specMap = {str(item.get("key") or ""): item for item in params}
    for key in sorted(values or {}):
        if key not in specMap:
            issues.append(
                {
                    "key": key,
                    "code": "RULE_PARAM_UNKNOWN",
                    "reason": f"不支持的规则参数「{key}」",
                }
            )
    for key, spec in specMap.items():
        if key not in (values or {}):
            continue
        problem = _valueIssue(spec, values[key])
        if problem:
            issues.append({"key": key, "code": problem[0], "reason": problem[1]})
    return issues


def checkConflicts(conflicts, values: dict) -> list[dict]:
    """跨字段冲突（03 §3.2）：声明式规则，返回问题清单。

    规则形状：`{"when": {key: 期望值}, "requires": {key: 期望值}, "key": 归因字段, "message": 中文原因}`。
    `when` 全部命中而 `requires` 未全部命中即冲突；族差异因此只落在声明里，不写分支代码。
    """
    issues: list[dict] = []
    for rule in conflicts or ():
        when = rule.get("when") or {}
        if not when or any(values.get(key) != value for key, value in when.items()):
            continue
        requires = rule.get("requires") or {}
        if requires and all(values.get(key) == value for key, value in requires.items()):
            continue
        issues.append(
            {
                "key": str(rule.get("key") or next(iter(when), "")),
                "code": "RULE_CONFIG_INVALID",
                "reason": str(rule.get("message") or "规则项之间存在冲突"),
            }
        )
    return issues


# ---------------------------------------------------------------- capability 自检


def checkCapability(capability, params=None) -> list[str]:
    """导入期自检（03 §2.2、§9.1–§9.3）：返回问题清单，空 = 通过。

    `params` 传入族的内部 schema 时，额外校验 `capability.params` 与声明逐字段一致
    （防止「文档里没有、代码里冒出来参数」）。
    """
    issues: list[str] = []
    if not isinstance(capability, dict) or not capability:
        return ["capabilityJson 缺失或不是对象"]

    missing = [key for key in CAPABILITY_KEYS if key not in capability]
    extra = sorted(set(capability) - set(CAPABILITY_KEYS))
    if missing:
        issues.append("capability 缺字段：" + ", ".join(missing))
    if extra:
        issues.append("capability 含未声明字段：" + ", ".join(extra))

    issues.extend(_checkPool("decks", capability.get("decks"), needJokers=True))
    issues.extend(_checkPool("players", capability.get("players"), needJokers=False))
    issues.extend(_checkPatterns(capability.get("patterns")))
    issues.extend(_checkActions(capability.get("actions")))

    paramSpecs = capability.get("params")
    issues.extend(_checkParams(paramSpecs))
    issues.extend(_checkSwitches(capability.get("switches"), paramSpecs))
    issues.extend(_checkPoolParams(capability, paramSpecs))
    issues.extend(_checkScoring(capability.get("scoring")))

    if params is not None and paramSpecs != publicParams(params):
        issues.append("capability.params 与族参数声明不一致（params.py）")
    return issues


def _checkPool(name: str, pool, needJokers: bool) -> list[str]:
    if not isinstance(pool, dict):
        return [f"capability.{name} 必须是对象"]
    issues: list[str] = []
    allowed = pool.get("allowed")
    if not isinstance(allowed, list) or not allowed:
        issues.append(f"capability.{name}.allowed 必须是非空数组")
        allowed = []
    elif any(isinstance(item, bool) or not isinstance(item, int) or item <= 0 for item in allowed):
        issues.append(f"capability.{name}.allowed 只能放正整数")
    elif len(set(allowed)) != len(allowed):
        issues.append(f"capability.{name}.allowed 不能重复")
    default = pool.get("default")
    if default not in allowed:
        issues.append(f"capability.{name}.default 必须在 allowed 内")
    if needJokers and not isinstance(pool.get("jokers"), str):
        issues.append(f"capability.{name}.jokers 必须是字符串")
    return issues


def _checkPatterns(patterns) -> list[str]:
    if not isinstance(patterns, list) or not patterns:
        return ["capability.patterns 必须是非空数组"]
    issues: list[str] = []
    seen: set[str] = set()
    for item in patterns:
        if not isinstance(item, dict):
            issues.append("capability.patterns 的元素必须是对象")
            continue
        patternID = str(item.get("id") or "")
        if not _SNAKE_CASE.match(patternID):
            issues.append(f"capability.patterns 的 id 必须是 snake_case：{patternID or '(空)'}")
        if not str(item.get("name") or "").strip():
            issues.append(f"capability.patterns.{patternID} 缺 name")
        if patternID in seen:
            issues.append(f"capability.patterns 的 id 重复：{patternID}")
        seen.add(patternID)
    return issues


def _checkActions(actions) -> list[str]:
    if not isinstance(actions, list) or not actions:
        return ["capability.actions 必须是非空数组"]
    issues: list[str] = []
    seen: set[str] = set()
    for item in actions:
        actionID = str(item or "")
        if not _SNAKE_CASE.match(actionID):
            issues.append(f"capability.actions 的取值必须是 snake_case：{actionID or '(空)'}")
        if actionID in seen:
            issues.append(f"capability.actions 的取值重复：{actionID}")
        seen.add(actionID)
    return issues


def _checkParams(paramSpecs) -> list[str]:
    if not isinstance(paramSpecs, list) or not paramSpecs:
        return ["capability.params 必须是非空数组"]
    issues: list[str] = []
    seen: set[str] = set()
    for item in paramSpecs:
        if not isinstance(item, dict):
            issues.append("capability.params 的元素必须是对象")
            continue
        extra = sorted(set(item) - set(_PARAM_SPEC_KEYS))
        if extra:
            issues.append("capability.params 含未声明键：" + ", ".join(extra))
        key = str(item.get("key") or "")
        if not _SNAKE_CASE.match(key):
            issues.append(f"capability.params 的 key 必须是 snake_case：{key or '(空)'}")
            continue
        if key in seen:
            issues.append(f"capability.params 的 key 重复：{key}")
        seen.add(key)
        issues.extend(_checkParamItem(key, item))
    return issues


def _checkParamItem(key: str, item: dict) -> list[str]:
    issues: list[str] = []
    typeName = str(item.get("type") or "")
    if typeName not in PARAM_TYPES:
        issues.append(f"参数「{key}」的 type 必须是 {'/'.join(PARAM_TYPES)}")
        return issues
    if not str(item.get("label") or "").strip():
        issues.append(f"参数「{key}」缺 label")
    if "default" not in item:
        issues.append(f"参数「{key}」缺 default")
        return issues

    default = item.get("default")
    if not _typeMatches(typeName, default):
        issues.append(f"参数「{key}」的默认值与 type={typeName} 不匹配")

    allowed = item.get("allowed")
    if allowed is not None:
        if not isinstance(allowed, list) or not allowed:
            issues.append(f"参数「{key}」的 allowed 必须是非空数组")
        elif default not in allowed:
            issues.append(f"参数「{key}」的默认值不在 allowed 内")

    low = item.get("min")
    high = item.get("max")
    if low is not None or high is not None:
        if not isinstance(low, int) or not isinstance(high, int):
            issues.append(f"参数「{key}」的 min/max 必须同时是整数")
        elif low > high:
            issues.append(f"参数「{key}」的 min 不能大于 max")
        elif isinstance(default, int) and not isinstance(default, bool):
            if default < low or default > high:
                issues.append(f"参数「{key}」的默认值不在 [{low},{high}] 内")

    if typeName == "object" and key == TURN_TIMEOUT_KEY:
        reason = turnTimeoutIssue(default)
        if reason:
            issues.append(f"参数「{key}」的默认值不合法：{reason}")

    scope = item.get("scope", "template")
    if scope not in PARAM_SCOPES:
        issues.append(f"参数「{key}」的 scope 必须是 {'/'.join(PARAM_SCOPES)}")
    return issues


def _typeMatches(typeName: str, value) -> bool:
    if typeName == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if typeName == "bool":
        return isinstance(value, bool)
    if typeName == "string":
        return isinstance(value, str)
    if typeName == "object":
        return isinstance(value, dict)
    return False


def _checkSwitches(switches, paramSpecs) -> list[str]:
    """`switches` 与 `params` 中 bool 键双向一致（03 §2.3：文档与代码不一致的拦截点）。"""
    if not isinstance(switches, list):
        return ["capability.switches 必须是数组"]
    boolKeys = {
        str(item.get("key") or "")
        for item in (paramSpecs or [])
        if isinstance(item, dict) and item.get("type") == "bool"
    }
    issues: list[str] = []
    for key in switches:
        if key not in boolKeys:
            issues.append(f"capability.switches 含未声明的开关：{key}")
    missing = sorted(boolKeys - set(switches))
    if missing:
        issues.append("capability.switches 缺少 bool 参数：" + ", ".join(missing))
    if len(set(switches)) != len(switches):
        issues.append("capability.switches 不能重复")
    return issues


def _checkPoolParams(capability: dict, paramSpecs) -> list[str]:
    """`decks` / `players` 在 `decks`/`players` 对象与 `params` 里各声明一次，必须一致。"""
    issues: list[str] = []
    specMap = {
        str(item.get("key") or ""): item
        for item in (paramSpecs or [])
        if isinstance(item, dict)
    }
    for key in ("decks", "players"):
        pool = capability.get(key)
        spec = specMap.get(key)
        if not isinstance(pool, dict) or spec is None:
            continue
        if spec.get("allowed") != pool.get("allowed"):
            issues.append(f"capability.{key}.allowed 与 params 中「{key}」不一致")
        if spec.get("default") != pool.get("default"):
            issues.append(f"capability.{key}.default 与 params 中「{key}」不一致")
    return issues


def _checkScoring(scoring) -> list[str]:
    if not isinstance(scoring, dict) or not scoring:
        return ["capability.scoring 必须是非空对象"]
    issues: list[str] = []
    for key in ("model", "score_unit"):
        if not str(scoring.get(key) or "").strip():
            issues.append(f"capability.scoring.{key} 不能为空")
    return issues


def checkPresetConfigs(presets, params, conflicts=()) -> list[str]:
    """预置模板自检（03 §2.2 第 6 项）：默认值补齐后必须通过参数与冲突校验。"""
    issues: list[str] = []
    specKeys = {str(item.get("key") or "") for item in params}
    for preset in presets or ():
        if not str(preset.template_code or "").strip():
            issues.append("预置模板缺 template_code")
            continue
        unknown = sorted(set(preset.config or {}) - specKeys)
        if unknown:
            issues.append(
                f"预置模板 {preset.template_code} 含未声明参数：" + ", ".join(unknown)
            )
        merged = mergeDefaults(params, preset.config)
        for issue in validateValues(params, preset.config or {}):
            issues.append(f"预置模板 {preset.template_code}：{issue['reason']}")
        for issue in checkConflicts(conflicts, merged):
            issues.append(f"预置模板 {preset.template_code}：{issue['reason']}")
    return issues
