"""规则域服务：族清单、模板增删改查、复制与规则快照冻结（03 §2–§6、04 §5）。

职责边界（01 §2）：
  - 路由只解析参数、调本模块、套响应模型；
  - 本模块负责权限（群成员 / 模板创建者 / 群管理员）、族能力校验、事务与错误码；
  - 所有 SQL 都在 `common/mysqlCommon.py` 的手写 query_* / insert_* / update_* 里。

口径：
  - 全局预置模板 `groupID=0`：登录即可读，任何群都能拿来开桌；`presetFlag='1'` 只读，
    要改只能「另存为群模板」（`copyTemplate`）；
  - 群模板：只有本群 ACTIVE 成员可见，创建者或群管理员可改/停用；
  - `ready` 是引擎自检值，不是数据库列（02 §3.5）：由 `game/families/registry.py`
    的导入期自检拼出，引擎未接入前恒为 false；
  - 族差异只走 capability：本模块不出现 `if ruleFamilyCode == "..."`（03 §7）。

校验三层（03 §3.1）：
  1) 键白名单 → `RULE_PARAM_UNKNOWN`（模板里出现 params 之外的键）；
  2) 类型 / 值域 → `RULE_DECKS_INVALID`、`RULE_PLAYERS_INVALID`、`RULE_TURN_TIMEOUT_INVALID`、
     `RULE_PARAM_VALUE_INVALID`（错误码取 04 §10.1 冻结集合，任务书里的
     `RULE_PARAM_OUT_OF_RANGE` 即此码的语义）；
  3) 跨字段冲突 → `RULE_CONFIG_INVALID`（任务书里的 `RULE_PARAM_CONFLICT`）。
  一次把所有问题拼进 `detail`，前端可逐项展示，不整包 500。
"""

from __future__ import annotations

import secrets

from common import miscCommon as misc
from common import mysqlCommon
from common.bizCommon import BizError
from common.loggingCommon import get_logger
from game.families import base
from game.families import registry
from processor import groupService

logger = get_logger("poker.rule")

# 快照结构版本（03 §6.1）：改结构或改洗牌/发牌算法必须 +1
SNAPSHOT_VERSION = 1

FAMILY_ENABLED = "ENABLED"

# 审计动作码（02 §3.12 白名单，不得随意新增）
ACTION_TEMPLATE_CREATE = "TEMPLATE_CREATE"
ACTION_TEMPLATE_UPDATE = "TEMPLATE_UPDATE"
ACTION_TEMPLATE_DELETE = "TEMPLATE_DELETE"
ACTION_TEMPLATE_COPY = "TEMPLATE_COPY"
TARGET_TEMPLATE = "RULE_TEMPLATE"

_TEMPLATE_NAME_MAX = 64
_DESCRIPTION_MAX = 400


class RuleServiceError(BizError):
    """规则域业务异常（HTTP 状态 + 错误码 + 中文提示）。"""


# ---------------------------------------------------------------- 小工具


def _text(row: dict, key: str) -> str:
    value = (row or {}).get(key)
    return "" if value is None else str(value).strip()


def _int(row: dict, key: str) -> int:
    return mysqlCommon.toIntSafe((row or {}).get(key))


def _flag(value) -> bool:
    return str(value or "").strip() in ("1", "true", "True")


def _iso(ymdhms: str) -> str:
    return misc.ymdhmsToIso(ymdhms) if ymdhms else ""


def _familyOrError(ruleFamilyCode: str) -> base.FamilyPlugin:
    """取族插件：未知族 → 404 RULE_FAMILY_NOT_FOUND。"""
    code = (ruleFamilyCode or "").strip()
    plugin = registry.get(code)
    if plugin is None:
        raise RuleServiceError("RULE_FAMILY_NOT_FOUND", "玩法族不存在")
    return plugin


def _raiseIssues(issues: list[dict]) -> None:
    """把逐项校验结果合成一个业务异常：code 取第一条，detail 列出全部原因。"""
    if not issues:
        return
    detail = "；".join(issue["reason"] for issue in issues)
    raise RuleServiceError(issues[0]["code"], detail)


def _normalizeConfig(plugin: base.FamilyPlugin | None, config: dict | None) -> dict:
    """出参用的 config：默认值补齐（未知键保留原样，便于暴露脏数据而不是悄悄丢弃）。"""
    if plugin is None:
        return dict(config or {})
    merged = base.mergeDefaults(plugin.params, config or {})
    return merged


# ---------------------------------------------------------------- 族


def isReady(row: dict) -> bool:
    """族是否可开桌（04 §5）：ENABLED + 引擎已实现 + 自检全绿 + 库里的能力与代码一致。"""
    code = _text(row, "ruleFamilyCode")
    if not code or (_text(row, "ruleFamilyStatus") or FAMILY_ENABLED).upper() != FAMILY_ENABLED:
        return False
    capability = row.get("capabilityJson")
    ready, issues = registry.isReady(
        code, capability if isinstance(capability, dict) and capability else None
    )
    if not ready:
        logger.debug("族未就绪 %s：%s", code, "；".join(issues))
    return ready


def familyOut(row: dict) -> dict:
    """04 §5 的 family 形状；capability 原样返回，前端据此动态渲染表单。"""
    code = _text(row, "ruleFamilyCode")
    plugin = registry.get(code)
    capability = row.get("capabilityJson")
    if not isinstance(capability, dict) or not capability:
        capability = dict(plugin.capability) if plugin else {}
    return {
        "rule_family_code": code,
        "rule_family_name": _text(row, "ruleFamilyName")
        or (plugin.display_name if plugin else code),
        "deck_set_code": _text(row, "deckSetCode") or (plugin.deck_set_code if plugin else ""),
        "status": _text(row, "ruleFamilyStatus") or FAMILY_ENABLED,
        "sort_order": _int(row, "sortOrder"),
        "ready": isReady(row),
        "capability": capability,
    }


def listFamilies(loginID: str) -> list[dict]:
    """规则族清单（04 §5 #19）：登录即可读。"""
    rows = mysqlCommon.query_pk_rule_family_list()
    return [familyOut(row) for row in rows]


# ---------------------------------------------------------------- 校验


def validateTemplateConfig(ruleFamilyCode: str, rawConfig: dict | None) -> dict:
    """模板参数校验（03 §3.1）：返回默认值补齐后的完整参数对象。

    未知键 → `RULE_PARAM_UNKNOWN`；类型/值域 → 各自细粒度错误码；跨字段冲突 →
    `RULE_CONFIG_INVALID`。不落库、不改任何表。
    """
    plugin = _familyOrError(ruleFamilyCode)
    values = dict(rawConfig or {})
    merged = base.mergeDefaults(plugin.params, values)
    issues = base.validateValues(plugin.params, values)
    issues.extend(base.checkConflicts(plugin.conflicts, merged))
    _raiseIssues(issues)
    return merged


def validateTurnTimeout(value) -> dict:
    """出牌限时独立校验（07 §0.5）：`enabled=false` 忽略 seconds，`enabled=true` 仅 10–120。

    模板与快照共用同一个口径；本函数由 `game.start`（S6）在合并本场限时时直接调用，
    保证「模板里的默认值」和「本场覆盖值」不会各校验一套。
    """
    reason = base.turnTimeoutIssue(value)
    if reason:
        raise RuleServiceError("RULE_TURN_TIMEOUT_INVALID", reason)
    payload = dict(value or {})
    enabled = bool(payload.get("enabled", False))
    seconds = payload.get("seconds")
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        seconds = 0
    return {"enabled": enabled, "seconds": seconds}


def validateRoomOverrides(ruleFamilyCode: str, overrides: dict | None) -> dict:
    """开桌/开局覆盖项：只允许 `scope="room"` 的参数（当前仅出牌限时，07 §0.5）。"""
    plugin = _familyOrError(ruleFamilyCode)
    values = dict(overrides or {})
    if not values:
        return {}
    issues = base.validateValues(plugin.params, values)
    for key in sorted(values):
        spec = plugin.paramSpec(key)
        if spec is not None and spec.get("scope", "template") != "room":
            issues.append(
                {
                    "key": key,
                    "code": "RULE_PARAM_UNKNOWN",
                    "reason": f"「{spec.get('label') or key}」只能由模板决定，开桌不能覆盖",
                }
            )
    _raiseIssues(issues)
    return values


# ---------------------------------------------------------------- 模板


def templateOut(row: dict) -> dict:
    """04 §5 的 template 形状（`config` 已按族默认值补齐）。"""
    code = _text(row, "ruleFamilyCode")
    createdAt = _text(row, "regYMDHMS")
    return {
        "rec_id": _int(row, "recID"),
        "template_code": _text(row, "templateCode"),
        "rule_family_code": code,
        "group_id": _int(row, "groupID"),
        "template_name": _text(row, "templateName"),
        "description": _text(row, "description"),
        "preset": _flag(row.get("presetFlag")),
        "owner_login_id": _text(row, "ownerLoginID") or None,
        "active": _flag(row.get("activeFlag")),
        "config": _normalizeConfig(registry.get(code), row.get("configJson")),
        "created_at": _iso(createdAt),
        "updated_at": _iso(_text(row, "modifyYMDHMS") or createdAt),
    }


def _loadTemplate(templateID: int) -> dict:
    row = mysqlCommon.query_pk_rule_template_by_id(templateID)
    if not row:
        raise RuleServiceError("TEMPLATE_NOT_FOUND", "规则模板不存在")
    return row


def _assertVisible(loginID: str, row: dict, groupID: int) -> dict:
    """可见性：预置放行；本群模板要求 ACTIVE 成员；跨群一律 403（不泄露是否存在）。"""
    templateGroupID = _int(row, "groupID")
    if templateGroupID == 0:
        return {}
    if templateGroupID != mysqlCommon.toIntSafe(groupID):
        raise RuleServiceError("NOT_GROUP_MEMBER", "不能使用其他群的规则模板")
    return groupService.assertMember(loginID, templateGroupID)


def _assertEditable(loginID: str, row: dict, groupID: int) -> dict:
    """可改/可停用：非预置 + （创建者 或 群主/群管理员）。"""
    if _flag(row.get("presetFlag")):
        raise RuleServiceError("TEMPLATE_PRESET_READONLY")
    memberRow = _assertVisible(loginID, row, groupID)
    if _text(row, "ownerLoginID") == loginID:
        return memberRow
    if _text(memberRow, "memberRole") in groupService.MANAGE_ROLES:
        return memberRow
    raise RuleServiceError("FORBIDDEN", "这套规则不是你的")


def _assertManager(loginID: str, row: dict, groupID: int) -> dict:
    """删除类操作：非预置 + 群主/群管理员（04 §5 #24）。"""
    if _flag(row.get("presetFlag")):
        raise RuleServiceError("TEMPLATE_PRESET_READONLY")
    memberRow = _assertVisible(loginID, row, groupID)
    if _text(memberRow, "memberRole") not in groupService.MANAGE_ROLES:
        raise RuleServiceError("NOT_GROUP_ADMIN")
    return memberRow


def _requireName(templateName: str) -> str:
    name = (templateName or "").strip()
    if not name:
        raise RuleServiceError("TEMPLATE_NAME_REQUIRED")
    return name[:_TEMPLATE_NAME_MAX]


def _newTemplateCode(ruleFamilyCode: str) -> str:
    """模板编码（幂等键）：族编码 + 随机后缀，长度 ≤ 32（02 §3.6）。"""
    prefix = "".join(
        char for char in (ruleFamilyCode or "tpl").lower() if char.isalnum() or char == "_"
    )[:20]
    return f"{prefix}_{secrets.token_hex(4)}"


def _audit(groupID: int, operatorLoginID: str, actionCode: str, targetID: str,
           detail: dict) -> None:
    """写审计（事务内）：失败即回滚，避免「改了数据没有留痕」（01 §7.4）。"""
    now = misc.getTime()
    rtn = mysqlCommon.insert_pk_audit_log(
        mysqlCommon.PK_AUDIT_LOG_TABLE,
        {
            "groupID": mysqlCommon.toIntSafe(groupID),
            "operatorLoginID": operatorLoginID,
            "actionCode": actionCode,
            "targetType": TARGET_TEMPLATE,
            "targetID": (targetID or "")[:64],
            "detailJson": detail or {},
            "createdYMDHMS": now,
            "regID": operatorLoginID,
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if rtn <= 0:
        raise RuleServiceError("DB_WRITE_FAILED")


def _insertTemplate(dataSet: dict) -> int:
    recID = mysqlCommon.insert_pk_rule_template(
        mysqlCommon.PK_RULE_TEMPLATE_TABLE, dataSet
    )
    if recID <= 0:
        raise RuleServiceError("DB_WRITE_FAILED")
    return recID


def listTemplates(
    loginID: str, groupID: int, ruleFamilyCode: str = ""
) -> list[dict]:
    """模板列表：本群自有 + 全局预置，只列启用项（04 §5 #20）。"""
    groupService.assertMember(loginID, groupID)
    rows = mysqlCommon.query_pk_rule_template_list(groupID, ruleFamilyCode)
    return [templateOut(row) for row in rows]


def getTemplate(loginID: str, groupID: int, templateID: int) -> dict:
    """模板详情：本群成员或全局预置（04 §5 #22）。"""
    row = _loadTemplate(templateID)
    _assertVisible(loginID, row, groupID)
    return templateOut(row)


def createTemplate(
    loginID: str,
    groupID: int,
    ruleFamilyCode: str,
    templateName: str,
    description: str = "",
    rawConfig: dict | None = None,
) -> dict:
    """新建群模板（04 §5 #21）：只产生 `presetFlag='0'`，预置模板只由种子写入。"""
    groupService.assertMember(loginID, groupID)
    plugin = _familyOrError(ruleFamilyCode)
    name = _requireName(templateName)
    config = validateTemplateConfig(plugin.family_code, rawConfig)

    now = misc.getTime()
    dataSet = {
        "templateCode": _newTemplateCode(plugin.family_code),
        "groupID": mysqlCommon.toIntSafe(groupID),
        "ruleFamilyCode": plugin.family_code,
        "templateName": name,
        "description": (description or "").strip()[:_DESCRIPTION_MAX],
        "configJson": config,
        "presetFlag": "0",
        "ownerLoginID": loginID,
        "activeFlag": "1",
        "sortOrder": mysqlCommon.query_pk_rule_template_next_sort(
            groupID, plugin.family_code
        ),
        "regID": loginID,
        "regYMDHMS": now,
        "delFlag": "0",
    }
    with mysqlCommon.transaction():
        recID = _insertTemplate(dataSet)
        _audit(
            groupID,
            loginID,
            ACTION_TEMPLATE_CREATE,
            str(recID),
            {
                "templateCode": dataSet["templateCode"],
                "ruleFamilyCode": plugin.family_code,
                "templateName": name,
            },
        )
    logger.info(
        "模板创建 login=%s group=%s family=%s code=%s",
        loginID,
        groupID,
        plugin.family_code,
        dataSet["templateCode"],
    )
    return templateOut(_loadTemplate(recID))


def updateTemplate(
    loginID: str,
    groupID: int,
    templateID: int,
    templateName: str | None = None,
    description: str | None = None,
    rawConfig: dict | None = None,
    activeFlag: bool | None = None,
    ruleFamilyCode: str | None = None,
) -> dict:
    """改模板（04 §5 #23）：创建者或群管理员；预置模板 403；族不可改。"""
    row = _loadTemplate(templateID)
    if ruleFamilyCode is not None and ruleFamilyCode.strip() != _text(row, "ruleFamilyCode"):
        raise RuleServiceError("TEMPLATE_FAMILY_MISMATCH")
    _assertEditable(loginID, row, groupID)

    dataSet: dict = {}
    if templateName is not None:
        dataSet["templateName"] = _requireName(templateName)
    if description is not None:
        dataSet["description"] = description.strip()[:_DESCRIPTION_MAX]
    if rawConfig is not None:
        dataSet["configJson"] = validateTemplateConfig(
            _text(row, "ruleFamilyCode"), rawConfig
        )
    if activeFlag is not None:
        dataSet["activeFlag"] = "1" if activeFlag else "0"

    if dataSet:
        dataSet["modifyID"] = loginID
        dataSet["modifyYMDHMS"] = misc.getTime()
        with mysqlCommon.transaction():
            affected = mysqlCommon.update_pk_rule_template(
                mysqlCommon.PK_RULE_TEMPLATE_TABLE, templateID, dataSet
            )
            if affected < 0:
                raise RuleServiceError("DB_WRITE_FAILED")
            _audit(
                groupID,
                loginID,
                ACTION_TEMPLATE_UPDATE,
                str(templateID),
                {"changed": sorted(dataSet)},
            )
    return templateOut(_loadTemplate(templateID))


def deactivateTemplate(loginID: str, groupID: int, templateID: int) -> dict:
    """停用模板（软态 `activeFlag='0'`）：房间快照不受影响（03 §6.2）。"""
    return updateTemplate(loginID, groupID, templateID, activeFlag=False)


def deleteTemplate(loginID: str, groupID: int, templateID: int) -> dict:
    """删除模板（软删 `delFlag='1'`，04 §5 #24）：仅群主/管理员，预置不可删。"""
    row = _loadTemplate(templateID)
    _assertManager(loginID, row, groupID)
    with mysqlCommon.transaction():
        affected = mysqlCommon.update_pk_rule_template(
            mysqlCommon.PK_RULE_TEMPLATE_TABLE,
            templateID,
            {
                "delFlag": "1",
                "activeFlag": "0",
                "modifyID": loginID,
                "modifyYMDHMS": misc.getTime(),
            },
        )
        if affected < 0:
            raise RuleServiceError("DB_WRITE_FAILED")
        _audit(
            groupID,
            loginID,
            ACTION_TEMPLATE_DELETE,
            str(templateID),
            {"templateCode": _text(row, "templateCode")},
        )
    return {"ok": True}


def copyTemplate(
    loginID: str,
    groupID: int,
    templateID: int,
    templateName: str | None = None,
) -> dict:
    """复制为群模板（04 §5 #25）：预置模板改不动，但可以复制后编辑。"""
    groupService.assertMember(loginID, groupID)
    source = _loadTemplate(templateID)
    _assertVisible(loginID, source, groupID)
    familyCode = _text(source, "ruleFamilyCode")
    # 复制也按目标族的当前能力复核一次：库里残留的旧配置可能已不符合声明
    config = validateTemplateConfig(familyCode, source.get("configJson") or {})
    name = _requireName(templateName or f"{_text(source, 'templateName')} 副本")

    now = misc.getTime()
    dataSet = {
        "templateCode": _newTemplateCode(familyCode),
        "groupID": mysqlCommon.toIntSafe(groupID),
        "ruleFamilyCode": familyCode,
        "templateName": name,
        "description": _text(source, "description")[:_DESCRIPTION_MAX],
        "configJson": config,
        "presetFlag": "0",
        "ownerLoginID": loginID,
        "activeFlag": "1",
        "sortOrder": mysqlCommon.query_pk_rule_template_next_sort(groupID, familyCode),
        "regID": loginID,
        "regYMDHMS": now,
        "delFlag": "0",
    }
    with mysqlCommon.transaction():
        recID = _insertTemplate(dataSet)
        _audit(
            groupID,
            loginID,
            ACTION_TEMPLATE_COPY,
            str(recID),
            {
                "sourceTemplateID": mysqlCommon.toIntSafe(templateID),
                "sourceTemplateCode": _text(source, "templateCode"),
                "templateCode": dataSet["templateCode"],
                "ruleFamilyCode": familyCode,
            },
        )
    return templateOut(_loadTemplate(recID))


# ---------------------------------------------------------------- 快照


def buildSnapshot(
    ruleFamilyCode: str,
    templateID: int,
    overrides: dict | None = None,
    frozenAt: str = "",
) -> dict:
    """规则快照（03 §6.1、§6.2）：读模板 → 合并默认 → 逐项校验 → 冻结。

    返回 `{snapshotVersion, ruleFamilyCode, templateID, templateName, params, frozenAt}`，
    五个键名保持 camelCase（与协议其余 snake_case 字段不同，见 04 §1 注）。
    生成后调用方只写不改：本函数每次返回全新对象，改模板不会影响已生成的快照。

    `overrides` 只接受 `scope="room"` 的参数（当前仅出牌限时）：07 §0.5 规定
    限时只写本场快照、不改群模板，因此覆盖项不进 `pk_rule_template`。
    """
    plugin = _familyOrError(ruleFamilyCode)
    templateID = mysqlCommon.toIntSafe(templateID)
    row = _loadTemplate(templateID)
    if _text(row, "ruleFamilyCode") != plugin.family_code:
        raise RuleServiceError("TEMPLATE_FAMILY_MISMATCH")

    params = validateTemplateConfig(plugin.family_code, row.get("configJson") or {})
    params.update(validateRoomOverrides(plugin.family_code, overrides))
    params[base.TURN_TIMEOUT_KEY] = validateTurnTimeout(params.get(base.TURN_TIMEOUT_KEY))

    return {
        "snapshotVersion": SNAPSHOT_VERSION,
        "ruleFamilyCode": plugin.family_code,
        "templateID": templateID,
        "templateName": _text(row, "templateName"),
        "params": params,
        "frozenAt": frozenAt or misc.getTime(),
    }


def previewSnapshot(
    loginID: str, groupID: int, templateID: int, overrides: dict | None = None
) -> dict:
    """快照预览（S5 新增端点）：可见性校验后按开桌口径冻结一份，不写任何表。

    S6 的 `POST /api/rooms` 复用 `buildSnapshot()`，本端点只解决「开桌前先看一眼」。
    """
    row = _loadTemplate(templateID)
    _assertVisible(loginID, row, groupID)
    return buildSnapshot(_text(row, "ruleFamilyCode"), templateID, overrides)
