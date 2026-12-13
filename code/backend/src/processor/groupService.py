"""好友群域服务：群、成员、群上下文与用户偏好（01 §6、04 §3/§4）。

职责：
  1) 群与成员的读写编排：跨表写一律走 `mysqlCommon.transaction()`，禁止外键，关系由事务保证；
  2) 权限断言：`assertMember` / `assertGroupAdmin` 是群域隔离的唯一判定入口；
  3) 审计：GROUP_CREATE / GROUP_UPDATE / MEMBER_ADD / MEMBER_UPDATE / MEMBER_REMOVE / OWNER_TRANSFER
     与业务写同一事务落 `pk_audit_log`（01 §7.4：群成员变更必须原子）；
  4) 协议映射：本模块对外返回 04 的 snake_case 形状，路由层只做 HTTP 转换。

红线（S4 硬约束）：
  - 群域查询一律带 groupID（SQL 侧限定），不做「全库扫描再内存过滤」；
  - 群不存在与非成员**同一个错误码与文案**（NOT_GROUP_MEMBER），不泄露群是否存在；
  - 成员角色只允许 OWNER / ADMIN / MEMBER；OWNER 全群唯一，只能经 transferOwner 变更；
  - 成员只能由 OWNER/ADMIN 按 loginID 添加，账号存在性由账号服务 AIA0 校验。

与 04 §3 的差异（任务书要求）：04 原文写「OWNER 不可转让，走运维脚本」，
S4 任务书要求 `transferOwner` 同一事务完成转让，故新增
`POST /api/groups/{group_code}/transfer-owner` 与 `OWNER_TRANSFER` 审计动作码。
"""

from __future__ import annotations

import re
import secrets

from common import accountClient
from common import miscCommon as misc
from common import mysqlCommon
from common.bizCommon import BizError
from common.loggingCommon import get_logger
from processor import accountService

logger = get_logger("poker.group")

# ---- 群状态（02 §3.2） ----
GROUP_ENABLED = "ENABLED"
GROUP_DISABLED = "DISABLED"

# ---- 成员角色与状态（02 §3.3、04 §3） ----
ROLE_OWNER = "OWNER"
ROLE_ADMIN = "ADMIN"
ROLE_MEMBER = "MEMBER"
MEMBER_ROLES = (ROLE_OWNER, ROLE_ADMIN, ROLE_MEMBER)
# 只能由接口授予的角色：OWNER 由建群唯一确定，之后只经 transferOwner 变更
ASSIGNABLE_ROLES = (ROLE_ADMIN, ROLE_MEMBER)
MANAGE_ROLES = (ROLE_OWNER, ROLE_ADMIN)

STATUS_ACTIVE = "ACTIVE"
STATUS_DISABLED = "DISABLED"
STATUS_LEFT = "LEFT"

# ---- 审计动作码（02 §3.12 白名单） ----
ACTION_GROUP_CREATE = "GROUP_CREATE"
ACTION_GROUP_UPDATE = "GROUP_UPDATE"
ACTION_MEMBER_ADD = "MEMBER_ADD"
ACTION_MEMBER_UPDATE = "MEMBER_UPDATE"
ACTION_MEMBER_REMOVE = "MEMBER_REMOVE"
ACTION_OWNER_TRANSFER = "OWNER_TRANSFER"

TARGET_GROUP = "GROUP"
TARGET_MEMBER = "MEMBER"

# 群编码：小写字母、数字与下划线，2–32 位（04 §10.1 GROUP_CODE_INVALID）
_GROUP_CODE_PATTERN = re.compile(r"^[a-z0-9_]{2,32}$")
_GROUP_NAME_MAX = 64
_CODE_GEN_MAX_TRY = 5

_DEFAULT_SOUND_VOLUME = 70
_CARD_SORT_MODES = ("rank", "suit")

_PREFS_COLUMNS = {
    "sound_enabled": "soundEnabledFlag",
    "sound_volume": "soundVolume",
    "chat_sound": "chatSoundFlag",
    "card_sort_mode": "cardSortMode",
    "skin_code": "skinCode",
    "last_group_id": "lastGroupID",
}


class GroupServiceError(BizError):
    """群域业务异常：错误码与文案取自 04 §10.1（`common.bizCommon`）。"""


# ---------------------------------------------------------------- 基础工具


def normalizeLoginID(loginID: str) -> str:
    return accountService.normalizeLoginID(loginID)


def normalizeGroupCode(rawCode: str) -> str:
    """群编码归一：去空白 + 小写；格式不符 → GROUP_CODE_INVALID（04 §10.1）。"""
    code = (rawCode or "").strip().lower()
    if not _GROUP_CODE_PATTERN.match(code):
        raise GroupServiceError("GROUP_CODE_INVALID")
    return code


def _lookupGroupCode(rawCode: str) -> str:
    """查询用群编码：格式不符直接视为「不存在」，避免用 400 探测编码规则。"""
    code = (rawCode or "").strip().lower()
    return code if _GROUP_CODE_PATTERN.match(code) else ""


def _normalizeGroupName(groupName: str) -> str:
    name = (groupName or "").strip()
    if not name:
        raise GroupServiceError("BAD_REQUEST", "请填写好友群名称")
    if len(name) > _GROUP_NAME_MAX:
        raise GroupServiceError("BAD_REQUEST", f"好友群名称最多 {_GROUP_NAME_MAX} 字")
    return name


def _generateGroupCode(groupName: str) -> str:
    """按名称生成群编码（小写字母 + 数字）：中文名没有可用字符时回落到随机码。"""
    base = re.sub(r"[^a-z0-9]", "", (groupName or "").lower())[:24]
    if len(base) < 2:
        base = "g" + secrets.token_hex(4)
    if base[0].isdigit():
        base = "g" + base
    base = base[:26]

    for index in range(_CODE_GEN_MAX_TRY):
        candidate = base if index == 0 else f"{base}{secrets.token_hex(1)}"[:32]
        if not mysqlCommon.query_pk_group_by_code(candidate, includeDeleted=True):
            return candidate
    raise GroupServiceError("GROUP_CODE_EXISTS")


def _groupOrMemberError() -> GroupServiceError:
    """群不存在 / 非成员 / 跨群：同一错误，不泄露群是否存在。"""
    return GroupServiceError("NOT_GROUP_MEMBER")


def _assertGroupEnabled(groupRow: dict) -> None:
    status = str(groupRow.get("groupStatus") or GROUP_ENABLED)
    if status != GROUP_ENABLED:
        raise GroupServiceError("GROUP_DISABLED")


def _audit(groupID: int, operatorLoginID: str, actionCode: str, targetType: str,
           targetID: str, detail: dict) -> None:
    """写审计（事务内）：失败即回滚，避免「改了数据没有留痕」。"""
    now = misc.getTime()
    rtn = mysqlCommon.insert_pk_audit_log(
        mysqlCommon.PK_AUDIT_LOG_TABLE,
        {
            "groupID": mysqlCommon.toIntSafe(groupID),
            "operatorLoginID": operatorLoginID,
            "actionCode": actionCode,
            "targetType": targetType,
            "targetID": (targetID or "")[:64],
            "detailJson": detail or {},
            "createdYMDHMS": now,
            "regID": operatorLoginID,
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if rtn <= 0:
        raise GroupServiceError("DB_WRITE_FAILED")


def _insertMember(dataSet: dict) -> int:
    rtn = mysqlCommon.insert_pk_group_member(mysqlCommon.PK_GROUP_MEMBER_TABLE, dataSet)
    if rtn <= 0:
        raise GroupServiceError("DB_WRITE_FAILED")
    return rtn


def _updateGroupRow(groupID: int, dataSet: dict) -> None:
    rtn = mysqlCommon.update_pk_group(mysqlCommon.PK_GROUP_TABLE, groupID, dataSet)
    if rtn < 0:
        raise GroupServiceError("DB_WRITE_FAILED")


def _updateMemberRow(recID: int, dataSet: dict) -> None:
    rtn = mysqlCommon.update_pk_group_member(
        mysqlCommon.PK_GROUP_MEMBER_TABLE, recID, dataSet
    )
    if rtn < 0:
        raise GroupServiceError("DB_WRITE_FAILED")


def _upsertLastGroup(loginID: str, groupID: int) -> None:
    """写 pk_user_pref.lastGroupID：无行则建、有行则改（事务内调用）。"""
    now = misc.getTime()
    prefRow = mysqlCommon.query_pk_user_pref(loginID)
    if prefRow:
        recID = mysqlCommon.toIntSafe(prefRow.get("recID"))
        if recID <= 0:
            raise GroupServiceError("DB_WRITE_FAILED")
        rtn = mysqlCommon.update_pk_user_pref(
            mysqlCommon.PK_USER_PREF_TABLE,
            recID,
            {"lastGroupID": groupID, "modifyID": loginID, "modifyYMDHMS": now},
        )
        if rtn < 0:
            raise GroupServiceError("DB_WRITE_FAILED")
        return

    rtn = mysqlCommon.insert_pk_user_pref(
        mysqlCommon.PK_USER_PREF_TABLE,
        {
            "loginID": loginID,
            "lastGroupID": groupID,
            "soundEnabledFlag": "1",
            "soundVolume": _DEFAULT_SOUND_VOLUME,
            "chatSoundFlag": "1",
            "cardSortMode": "rank",
            "regID": loginID,
            "regYMDHMS": now,
            "delFlag": "0",
        },
    )
    if rtn <= 0:
        raise GroupServiceError("DB_WRITE_FAILED")


# ---------------------------------------------------------------- 权限断言


def _groupRowOrError(groupID: int) -> dict:
    groupID = mysqlCommon.toIntSafe(groupID)
    groupRow = mysqlCommon.query_pk_group_by_id(groupID) if groupID > 0 else {}
    if not groupRow:
        raise _groupOrMemberError()
    return groupRow


def assertMember(loginID: str, groupID: int) -> dict:
    """断言 loginID 是 groupID 的 ACTIVE 成员；返回成员行。

    群不存在、非成员、跨群一律 NOT_GROUP_MEMBER（403，统一文案）；
    成员身份成立后群已停用 → GROUP_DISABLED（403）。
    """
    loginID = normalizeLoginID(loginID)
    if not loginID:
        raise GroupServiceError("UNAUTHORIZED")

    groupRow = _groupRowOrError(groupID)
    memberRow = mysqlCommon.query_pk_group_member(mysqlCommon.toIntSafe(groupID), loginID)
    if not memberRow:
        raise _groupOrMemberError()
    _assertGroupEnabled(groupRow)
    return memberRow


def assertGroupAdmin(loginID: str, groupID: int) -> dict:
    """断言 loginID 是群主或管理员；返回成员行。"""
    memberRow = assertMember(loginID, groupID)
    role = str(memberRow.get("memberRole") or ROLE_MEMBER)
    if role not in MANAGE_ROLES:
        raise GroupServiceError("NOT_GROUP_ADMIN")
    return memberRow


def resolveGroupContext(loginID: str, groupCode: str) -> dict:
    """解析群上下文（01 §6.1）：group_code -> 群 + 成员角色；失败即 403。

    出参键与 `main.deps.GroupContext` 一一对应。
    """
    code = _lookupGroupCode(groupCode)
    if not code:
        raise _groupOrMemberError()

    groupRow = mysqlCommon.query_pk_group_by_code(code)
    if not groupRow:
        raise _groupOrMemberError()

    groupID = mysqlCommon.toIntSafe(groupRow.get("recID"))
    memberRow = mysqlCommon.query_pk_group_member(groupID, normalizeLoginID(loginID))
    if not memberRow:
        raise _groupOrMemberError()

    _assertGroupEnabled(groupRow)
    return {
        "group_id": groupID,
        "group_code": str(groupRow.get("groupCode") or code),
        "group_name": str(groupRow.get("groupName") or ""),
        "owner_login_id": str(groupRow.get("ownerLoginID") or ""),
        "default_rule_family_code": str(groupRow.get("defaultRuleFamilyCode") or ""),
        "default_skin_code": str(groupRow.get("defaultSkinCode") or ""),
        "member_role": str(memberRow.get("memberRole") or ROLE_MEMBER),
        "group_status": str(groupRow.get("groupStatus") or GROUP_ENABLED),
    }


def defaultGroupCode(loginID: str) -> str:
    """缺省群：先取 pk_user_pref.lastGroupID，再回落第一个 ACTIVE 群；都没有返回 ""。"""
    loginID = normalizeLoginID(loginID)
    if not loginID:
        return ""

    prefRow = mysqlCommon.query_pk_user_pref(loginID)
    lastGroupID = mysqlCommon.toIntSafe(prefRow.get("lastGroupID"))
    if lastGroupID > 0:
        groupRow = mysqlCommon.query_pk_group_by_id(lastGroupID)
        if groupRow and mysqlCommon.query_pk_group_member(lastGroupID, loginID):
            return str(groupRow.get("groupCode") or "")

    rows = mysqlCommon.query_pk_group_list_by_login(loginID, limitNum=1)
    return str(rows[0].get("groupCode") or "") if rows else ""


# ---------------------------------------------------------------- 群：读


def groupOut(groupContext: dict) -> dict:
    """04 §3 的 group 形状（群上下文 + 成员数）。"""
    groupID = mysqlCommon.toIntSafe(groupContext.get("group_id"))
    return {
        "rec_id": groupID,
        "group_code": str(groupContext.get("group_code") or ""),
        "group_name": str(groupContext.get("group_name") or ""),
        "owner_login_id": str(groupContext.get("owner_login_id") or ""),
        "default_rule_family_code": str(groupContext.get("default_rule_family_code") or ""),
        "default_skin_code": str(groupContext.get("default_skin_code") or ""),
        "group_status": str(groupContext.get("group_status") or GROUP_ENABLED),
        "member_count": mysqlCommon.count_pk_group_members(groupID),
        "my_role": str(groupContext.get("member_role") or ROLE_MEMBER),
    }


def _publicGroupRow(row: dict) -> dict:
    """列表行（join 查询已带 memberRole / memberCount）-> 04 §3 的 group 形状。"""
    return {
        "rec_id": mysqlCommon.toIntSafe(row.get("recID")),
        "group_code": str(row.get("groupCode") or ""),
        "group_name": str(row.get("groupName") or ""),
        "owner_login_id": str(row.get("ownerLoginID") or ""),
        "default_rule_family_code": str(row.get("defaultRuleFamilyCode") or ""),
        "default_skin_code": str(row.get("defaultSkinCode") or ""),
        "group_status": str(row.get("groupStatus") or GROUP_ENABLED),
        "member_count": mysqlCommon.toIntSafe(row.get("memberCount")),
        "my_role": str(row.get("memberRole") or ROLE_MEMBER),
    }


def listMyGroups(loginID: str) -> list[dict]:
    """我的好友群（成员状态 ACTIVE，join 查询，不内存过滤）。"""
    loginID = normalizeLoginID(loginID)
    if not loginID:
        return []
    rows = mysqlCommon.query_pk_group_list_by_login(loginID)
    return [_publicGroupRow(row) for row in rows]


def getGroup(loginID: str, groupCode: str) -> dict:
    return groupOut(resolveGroupContext(loginID, groupCode))


# ---------------------------------------------------------------- 群：写


def createGroup(loginID: str, groupName: str, groupCode: str = "") -> dict:
    """建群：pk_group + OWNER 成员 + pref.lastGroupID + 审计，单事务。

    重复 groupCode → 409 GROUP_CODE_EXISTS（与 04 §3 一致，不做幂等返回）。
    """
    loginID = normalizeLoginID(loginID)
    if not loginID:
        raise GroupServiceError("UNAUTHORIZED")
    name = _normalizeGroupName(groupName)

    code = normalizeGroupCode(groupCode) if (groupCode or "").strip() else _generateGroupCode(name)
    if mysqlCommon.query_pk_group_by_code(code, includeDeleted=True):
        raise GroupServiceError("GROUP_CODE_EXISTS")

    now = misc.getTime()
    with mysqlCommon.transaction():
        groupID = mysqlCommon.insert_pk_group(
            mysqlCommon.PK_GROUP_TABLE,
            {
                "groupCode": code,
                "groupName": name,
                "ownerLoginID": loginID,
                "groupStatus": GROUP_ENABLED,
                "sortOrder": 0,
                "regID": loginID,
                "regYMDHMS": now,
                "delFlag": "0",
            },
        )
        if groupID <= 0:
            # 并发撞唯一键时生成版 insert 只返回 0：再查一次区分「编码被占」与「写库失败」
            if mysqlCommon.query_pk_group_by_code(code, includeDeleted=True):
                raise GroupServiceError("GROUP_CODE_EXISTS")
            raise GroupServiceError("DB_WRITE_FAILED")
        _insertMember(
            {
                "groupMemberKey": f"{groupID}_{loginID}",
                "groupID": groupID,
                "loginID": loginID,
                "memberRole": ROLE_OWNER,
                "memberStatus": STATUS_ACTIVE,
                "joinedYMDHMS": now,
                "regID": loginID,
                "regYMDHMS": now,
                "delFlag": "0",
            }
        )
        _upsertLastGroup(loginID, groupID)
        _audit(
            groupID,
            loginID,
            ACTION_GROUP_CREATE,
            TARGET_GROUP,
            code,
            {"groupCode": code, "groupName": name, "ownerLoginID": loginID},
        )

    logger.info(
        "建群 groupID=%s code=%s operator=%s", groupID, code, misc.maskLogin(loginID)
    )
    return getGroup(loginID, code)


def updateGroup(loginID: str, groupID: int, fields: dict) -> dict:
    """改群资料（OWNER/ADMIN）：group_name / default_rule_family_code / default_skin_code。

    生成版 update_pk_group 跳过空串，因此**无法用空串清空**默认玩法族/皮肤（S5 有对应端点后再补）。
    """
    memberRow = assertGroupAdmin(loginID, groupID)
    groupID = mysqlCommon.toIntSafe(groupID)

    groupRow = _groupRowOrError(groupID)
    dataSet: dict = {}
    before: dict = {}

    if "group_name" in fields:
        name = _normalizeGroupName(fields.get("group_name"))
        before["groupName"] = str(groupRow.get("groupName") or "")
        dataSet["groupName"] = name

    for key in ("default_rule_family_code", "default_skin_code"):
        if key not in fields:
            continue
        value = str(fields.get(key) or "").strip()
        if not value:
            continue
        if len(value) > 32:
            raise GroupServiceError("BAD_REQUEST", f"{key} 最多 32 位")
        column = "defaultRuleFamilyCode" if key == "default_rule_family_code" else "defaultSkinCode"
        before[column] = str(groupRow.get(column) or "")
        dataSet[column] = value

    if not dataSet:
        raise GroupServiceError("BAD_REQUEST", "没有需要修改的字段")

    now = misc.getTime()
    dataSet["modifyID"] = loginID
    dataSet["modifyYMDHMS"] = now

    with mysqlCommon.transaction():
        _updateGroupRow(groupID, dataSet)
        _audit(
            groupID,
            loginID,
            ACTION_GROUP_UPDATE,
            TARGET_GROUP,
            str(groupRow.get("groupCode") or ""),
            {"changed": {key: dataSet[key] for key in dataSet if key in before},
             "before": before},
        )

    updated = mysqlCommon.query_pk_group_by_id(groupID)
    return groupOut(
        {
            "group_id": groupID,
            "group_code": str(updated.get("groupCode") or ""),
            "group_name": str(updated.get("groupName") or ""),
            "owner_login_id": str(updated.get("ownerLoginID") or ""),
            "default_rule_family_code": str(updated.get("defaultRuleFamilyCode") or ""),
            "default_skin_code": str(updated.get("defaultSkinCode") or ""),
            "group_status": str(updated.get("groupStatus") or GROUP_ENABLED),
            "member_role": str(memberRow.get("memberRole") or ROLE_MEMBER),
        }
    )


# ---------------------------------------------------------------- 成员


def _publicMember(memberRow: dict, nickName: str) -> dict:
    return {
        "login_id": str(memberRow.get("loginID") or ""),
        "nick_name": (nickName or "").strip() or str(memberRow.get("loginID") or ""),
        "member_role": str(memberRow.get("memberRole") or ROLE_MEMBER),
        "member_status": str(memberRow.get("memberStatus") or STATUS_ACTIVE),
        "joined_at": misc.ymdhmsToIso(str(memberRow.get("joinedYMDHMS") or "")),
    }


def _currentMemberOut(groupID: int, loginID: str) -> dict:
    memberRow = mysqlCommon.query_pk_group_member_any(groupID, loginID)
    if not memberRow:
        raise GroupServiceError("MEMBER_NOT_FOUND")
    userRow = accountService.loadUserRow(loginID)
    return _publicMember(memberRow, str(userRow.get("nickName") or ""))


def listMembers(loginID: str, groupID: int) -> list[dict]:
    """群成员列表（群成员可见）：SQL 必带 groupID，含 USER_BASIC 昵称。"""
    assertMember(loginID, groupID)
    rows = mysqlCommon.query_pk_group_member_list(groupID)
    return [
        _publicMember(row, str(row.get("nickName") or ""))
        for row in rows
    ]


def _ensureAccount(loginID: str, operatorLoginID: str) -> None:
    """账号服务校验（AIA0）+ USER_BASIC 档案同步。

    - 下游不可达 → 503 ACCOUNT_SERVICE_UNAVAILABLE（不产生「半添加」成员）；
    - 账号不存在 → 404 ACCOUNT_USER_NOT_FOUND；
    - 账号停用 → 403 FORBIDDEN；
    - USER_BASIC 尚无档案（从未登录过）→ 写占位档案，待本人登录时补全（01 §5.2）。
    """
    exists, errCode = accountClient.chkUserExistEx(loginID)
    if errCode == accountClient.ERR_SVC_OFFLINE:
        raise GroupServiceError("ACCOUNT_SERVICE_UNAVAILABLE")
    if not exists:
        raise GroupServiceError("ACCOUNT_USER_NOT_FOUND")

    userRow = accountService.loadUserRow(loginID)
    if userRow:
        if str(userRow.get("activeFlag") or "1") == "0":
            raise GroupServiceError("FORBIDDEN", "该账号已被停用")
        return

    try:
        accountService.syncUserBasic(
            loginID, {"activeFlag": "1"}, operatorLoginID=operatorLoginID
        )
    except Exception as error:  # noqa: BLE001 档案同步失败不阻断加成员
        logger.warning("USER_BASIC 占位档案写入失败 loginID=%s err=%s",
                       misc.maskLogin(loginID), error)
        return
    logger.info(
        "成员 USER_BASIC 尚无档案，已写入占位行 loginID=%s（待本人登录补全）",
        misc.maskLogin(loginID),
    )


def addMember(loginID: str, groupID: int, targetLoginID: str, memberRole: str = ROLE_MEMBER) -> dict:
    """添加成员（OWNER/ADMIN）：角色只接受 ADMIN / MEMBER；已在群 → 400。"""
    assertGroupAdmin(loginID, groupID)
    groupID = mysqlCommon.toIntSafe(groupID)

    role = str(memberRole or ROLE_MEMBER).strip().upper()
    if role not in ASSIGNABLE_ROLES:
        raise GroupServiceError("BAD_REQUEST", "成员角色只能是 ADMIN 或 MEMBER")

    target = normalizeLoginID(targetLoginID)
    if not target:
        raise GroupServiceError("BAD_REQUEST", "请填写成员登录号")

    if mysqlCommon.query_pk_group_member(groupID, target):
        # 04 §10.1 把 MEMBER_ALREADY_EXISTS 归为 409；S4 验收清单要求 400，这里按验收口径收敛
        raise GroupServiceError("MEMBER_ALREADY_EXISTS", httpStatus=400)

    _ensureAccount(target, loginID)

    now = misc.getTime()
    existing = mysqlCommon.query_pk_group_member_any(groupID, target)
    revived = bool(existing)

    with mysqlCommon.transaction():
        if revived:
            recID = mysqlCommon.toIntSafe(existing.get("recID"))
            if recID <= 0:
                raise GroupServiceError("DB_WRITE_FAILED")
            _updateMemberRow(
                recID,
                {
                    "memberRole": role,
                    "memberStatus": STATUS_ACTIVE,
                    "joinedYMDHMS": now,
                    "delFlag": "0",
                    "modifyID": loginID,
                    "modifyYMDHMS": now,
                },
            )
        else:
            _insertMember(
                {
                    "groupMemberKey": f"{groupID}_{target}",
                    "groupID": groupID,
                    "loginID": target,
                    "memberRole": role,
                    "memberStatus": STATUS_ACTIVE,
                    "joinedYMDHMS": now,
                    "regID": loginID,
                    "regYMDHMS": now,
                    "delFlag": "0",
                }
            )
        _audit(
            groupID,
            loginID,
            ACTION_MEMBER_ADD,
            TARGET_MEMBER,
            target,
            {"loginID": target, "memberRole": role, "revived": revived},
        )

    logger.info(
        "加成员 groupID=%s target=%s role=%s operator=%s",
        groupID,
        misc.maskLogin(target),
        role,
        misc.maskLogin(loginID),
    )
    return _currentMemberOut(groupID, target)


def _validateNickName(nickName: str) -> str:
    """成员昵称：1–20 字，允许中文/字母/数字/符号，只做长度与空值校验。"""
    name = (nickName or "").strip()
    if not name:
        raise GroupServiceError("BAD_REQUEST", "请填写昵称")
    if len(name) > 20:
        raise GroupServiceError("BAD_REQUEST", "昵称最多 20 字")
    return name


def updateMember(loginID: str, groupID: int, targetLoginID: str,
                 memberRole: str | None = None, memberStatus: str | None = None,
                 nickName: str | None = None) -> dict:
    """改成员角色/状态/昵称（OWNER/ADMIN）。

    OWNER 不能改角色或状态，也不能被别人改昵称；本人可改自己的昵称。昵称以本地
    USER_BASIC 为准，账号服务回包不再覆盖（见 accountService.syncUserBasic）。
    """
    assertGroupAdmin(loginID, groupID)
    groupID = mysqlCommon.toIntSafe(groupID)
    target = normalizeLoginID(targetLoginID)
    if not target:
        raise GroupServiceError("BAD_REQUEST", "请填写成员登录号")
    newNickName = _validateNickName(nickName) if nickName is not None else None

    memberRow = mysqlCommon.query_pk_group_member_any(groupID, target)
    if not memberRow or str(memberRow.get("memberStatus") or "") == STATUS_LEFT:
        raise GroupServiceError("MEMBER_NOT_FOUND")
    currentRole = str(memberRow.get("memberRole") or "")
    if currentRole == ROLE_OWNER:
        if newNickName is not None and target != loginID:
            raise GroupServiceError("FORBIDDEN", "不能修改群主的昵称")
        if any(str(value or "").strip() for value in (memberRole, memberStatus)):
            raise GroupServiceError("MEMBER_IS_OWNER")

    currentNickName = str(accountService.loadUserRow(target).get("nickName") or "")
    before = {
        "memberRole": currentRole,
        "memberStatus": str(memberRow.get("memberStatus") or ""),
        "nickName": currentNickName,
    }
    dataSet: dict = {}

    if memberRole is not None and str(memberRole).strip() != "":
        role = str(memberRole).strip().upper()
        if role not in ASSIGNABLE_ROLES:
            raise GroupServiceError("BAD_REQUEST", "成员角色只能是 ADMIN 或 MEMBER")
        dataSet["memberRole"] = role

    if memberStatus is not None and str(memberStatus).strip() != "":
        status = str(memberStatus).strip().upper()
        if status not in (STATUS_ACTIVE, STATUS_DISABLED):
            raise GroupServiceError("BAD_REQUEST", "成员状态只能是 ACTIVE 或 DISABLED")
        dataSet["memberStatus"] = status

    renameNickName = newNickName is not None and newNickName != currentNickName
    if not dataSet and not renameNickName:
        raise GroupServiceError("BAD_REQUEST", "没有需要修改的字段")

    now = misc.getTime()
    if dataSet:
        dataSet["modifyID"] = loginID
        dataSet["modifyYMDHMS"] = now

    with mysqlCommon.transaction():
        if dataSet:
            _updateMemberRow(mysqlCommon.toIntSafe(memberRow.get("recID")), dataSet)
        if renameNickName and not accountService.updateNickName(target, newNickName, loginID):
            raise GroupServiceError("DB_WRITE_FAILED")
        _audit(
            groupID,
            loginID,
            ACTION_MEMBER_UPDATE,
            TARGET_MEMBER,
            target,
            {"loginID": target, "before": before,
             "after": {"memberRole": dataSet.get("memberRole", currentRole),
                       "memberStatus": dataSet.get("memberStatus", before["memberStatus"]),
                       "nickName": newNickName if renameNickName else currentNickName}},
        )

    return _currentMemberOut(groupID, target)


def removeMember(loginID: str, groupID: int, targetLoginID: str) -> dict:
    """移除成员（OWNER/ADMIN）：OWNER 不可移除；软删置 memberStatus=LEFT + delFlag=1。"""
    assertGroupAdmin(loginID, groupID)
    groupID = mysqlCommon.toIntSafe(groupID)
    target = normalizeLoginID(targetLoginID)

    memberRow = mysqlCommon.query_pk_group_member(groupID, target)
    if not memberRow:
        raise GroupServiceError("MEMBER_NOT_FOUND")
    if str(memberRow.get("memberRole") or "") == ROLE_OWNER:
        raise GroupServiceError("MEMBER_IS_OWNER")

    now = misc.getTime()
    with mysqlCommon.transaction():
        _updateMemberRow(
            mysqlCommon.toIntSafe(memberRow.get("recID")),
            {
                "memberStatus": STATUS_LEFT,
                "delFlag": "1",
                "modifyID": loginID,
                "modifyYMDHMS": now,
            },
        )
        _audit(
            groupID,
            loginID,
            ACTION_MEMBER_REMOVE,
            TARGET_MEMBER,
            target,
            {"loginID": target, "memberRole": str(memberRow.get("memberRole") or "")},
        )

    logger.info(
        "移成员 groupID=%s target=%s operator=%s",
        groupID,
        misc.maskLogin(target),
        misc.maskLogin(loginID),
    )
    return {"ok": True}


def transferOwner(loginID: str, groupID: int, targetLoginID: str) -> dict:
    """转让群主（仅现 OWNER）：同一事务内保证 OWNER 唯一。

    新群主 memberRole=OWNER；原群主降为 ADMIN（仍是群成员，保留管理能力）。
    """
    groupID = mysqlCommon.toIntSafe(groupID)
    memberRow = assertMember(loginID, groupID)
    if str(memberRow.get("memberRole") or "") != ROLE_OWNER:
        raise GroupServiceError("FORBIDDEN", "只有群主可以转让群主")

    target = normalizeLoginID(targetLoginID)
    if not target:
        raise GroupServiceError("BAD_REQUEST", "请填写新群主登录号")
    if target == loginID:
        raise GroupServiceError("BAD_REQUEST", "不能转让给自己")

    targetRow = mysqlCommon.query_pk_group_member(groupID, target)
    if not targetRow:
        raise GroupServiceError("MEMBER_NOT_FOUND")

    now = misc.getTime()
    # 群内所有 OWNER 行（SQL 带 groupID），除新群主外一律降为 ADMIN
    ownerRows = [
        row
        for row in mysqlCommon.query_pk_group_member_list(groupID)
        if str(row.get("memberRole") or "") == ROLE_OWNER
    ]

    with mysqlCommon.transaction():
        for row in ownerRows:
            rowLoginID = str(row.get("loginID") or "")
            if rowLoginID == target:
                continue
            _updateMemberRow(
                mysqlCommon.toIntSafe(row.get("recID")),
                {"memberRole": ROLE_ADMIN, "modifyID": loginID, "modifyYMDHMS": now},
            )
        _updateMemberRow(
            mysqlCommon.toIntSafe(targetRow.get("recID")),
            {"memberRole": ROLE_OWNER, "modifyID": loginID, "modifyYMDHMS": now},
        )
        _updateGroupRow(
            groupID,
            {"ownerLoginID": target, "modifyID": loginID, "modifyYMDHMS": now},
        )
        _audit(
            groupID,
            loginID,
            ACTION_OWNER_TRANSFER,
            TARGET_MEMBER,
            target,
            {"from": loginID, "to": target,
             "demoted": [str(row.get("loginID") or "") for row in ownerRows]},
        )

    logger.info(
        "转让群主 groupID=%s from=%s to=%s",
        groupID,
        misc.maskLogin(loginID),
        misc.maskLogin(target),
    )
    updatedGroup = mysqlCommon.query_pk_group_by_id(groupID)
    updatedMember = mysqlCommon.query_pk_group_member(groupID, loginID)
    return groupOut(
        {
            "group_id": groupID,
            "group_code": str(updatedGroup.get("groupCode") or ""),
            "group_name": str(updatedGroup.get("groupName") or ""),
            "owner_login_id": str(updatedGroup.get("ownerLoginID") or target),
            "default_rule_family_code": str(updatedGroup.get("defaultRuleFamilyCode") or ""),
            "default_skin_code": str(updatedGroup.get("defaultSkinCode") or ""),
            "group_status": str(updatedGroup.get("groupStatus") or GROUP_ENABLED),
            "member_role": str(updatedMember.get("memberRole") or ROLE_ADMIN),
        }
    )


# ---------------------------------------------------------------- 用户偏好


def _defaultPrefs() -> dict:
    return {
        "last_group_id": None,
        "skin_code": "",
        "sound_enabled": True,
        "sound_volume": _DEFAULT_SOUND_VOLUME,
        "chat_sound": True,
        "card_sort_mode": "rank",
    }


def getPrefs(loginID: str) -> dict:
    """GET /api/prefs：无行时返回默认值（只读，不建行）。"""
    loginID = normalizeLoginID(loginID)
    if not loginID:
        raise GroupServiceError("UNAUTHORIZED")

    prefRow = mysqlCommon.query_pk_user_pref(loginID)
    if not prefRow:
        return _defaultPrefs()

    volume = mysqlCommon.toIntSafe(prefRow.get("soundVolume"), _DEFAULT_SOUND_VOLUME)
    sortMode = str(prefRow.get("cardSortMode") or "rank")
    lastGroupID = mysqlCommon.toIntSafe(prefRow.get("lastGroupID"))
    return {
        "last_group_id": lastGroupID if lastGroupID > 0 else None,
        "skin_code": str(prefRow.get("skinCode") or ""),
        "sound_enabled": str(prefRow.get("soundEnabledFlag") or "1") != "0",
        "sound_volume": volume if 0 <= volume <= 100 else _DEFAULT_SOUND_VOLUME,
        "chat_sound": str(prefRow.get("chatSoundFlag") or "1") != "0",
        "card_sort_mode": sortMode if sortMode in _CARD_SORT_MODES else "rank",
    }


def updatePrefs(loginID: str, fields: dict) -> dict:
    """PATCH /api/prefs：只写显式给出的字段；last_group_id 必须是本人所在群。"""
    loginID = normalizeLoginID(loginID)
    if not loginID:
        raise GroupServiceError("UNAUTHORIZED")

    dataSet: dict = {}

    if "sound_volume" in fields:
        try:
            volume = int(fields.get("sound_volume"))
        except (TypeError, ValueError):
            raise GroupServiceError("PREF_VOLUME_INVALID") from None
        if volume < 0 or volume > 100:
            raise GroupServiceError("PREF_VOLUME_INVALID")
        dataSet[_PREFS_COLUMNS["sound_volume"]] = volume

    if "card_sort_mode" in fields:
        sortMode = str(fields.get("card_sort_mode") or "").strip().lower()
        if sortMode not in _CARD_SORT_MODES:
            raise GroupServiceError("PREF_SORT_MODE_INVALID")
        dataSet[_PREFS_COLUMNS["card_sort_mode"]] = sortMode

    if "sound_enabled" in fields:
        dataSet[_PREFS_COLUMNS["sound_enabled"]] = "1" if fields.get("sound_enabled") else "0"

    if "chat_sound" in fields:
        dataSet[_PREFS_COLUMNS["chat_sound"]] = "1" if fields.get("chat_sound") else "0"

    if "skin_code" in fields:
        skinCode = str(fields.get("skin_code") or "").strip()
        if len(skinCode) > 32:
            raise GroupServiceError("BAD_REQUEST", "皮肤编码最多 32 位")
        if skinCode:
            dataSet[_PREFS_COLUMNS["skin_code"]] = skinCode

    if "last_group_id" in fields:
        groupID = mysqlCommon.toIntSafe(fields.get("last_group_id"))
        if groupID <= 0:
            raise GroupServiceError("BAD_REQUEST", "last_group_id 必须是有效的群 ID")
        if not mysqlCommon.query_pk_group_member(groupID, loginID):
            raise GroupServiceError("NOT_GROUP_MEMBER")
        dataSet[_PREFS_COLUMNS["last_group_id"]] = groupID

    if not dataSet:
        raise GroupServiceError("BAD_REQUEST", "没有需要修改的字段")

    now = misc.getTime()
    prefRow = mysqlCommon.query_pk_user_pref(loginID)
    with mysqlCommon.transaction():
        if prefRow:
            recID = mysqlCommon.toIntSafe(prefRow.get("recID"))
            if recID <= 0:
                raise GroupServiceError("DB_WRITE_FAILED")
            dataSet["modifyID"] = loginID
            dataSet["modifyYMDHMS"] = now
            rtn = mysqlCommon.update_pk_user_pref(
                mysqlCommon.PK_USER_PREF_TABLE, recID, dataSet
            )
            if rtn < 0:
                raise GroupServiceError("DB_WRITE_FAILED")
        else:
            insertSet = {
                "loginID": loginID,
                "soundEnabledFlag": dataSet.get("soundEnabledFlag", "1"),
                "soundVolume": dataSet.get("soundVolume", _DEFAULT_SOUND_VOLUME),
                "chatSoundFlag": dataSet.get("chatSoundFlag", "1"),
                "cardSortMode": dataSet.get("cardSortMode", "rank"),
                "regID": loginID,
                "regYMDHMS": now,
                "delFlag": "0",
            }
            if "lastGroupID" in dataSet:
                insertSet["lastGroupID"] = dataSet["lastGroupID"]
            if "skinCode" in dataSet:
                insertSet["skinCode"] = dataSet["skinCode"]
            rtn = mysqlCommon.insert_pk_user_pref(mysqlCommon.PK_USER_PREF_TABLE, insertSet)
            if rtn <= 0:
                raise GroupServiceError("DB_WRITE_FAILED")

    return getPrefs(loginID)
