"""S4 群域隔离用例：mysqlCommon 用内存假表，账号服务 AIA0 用假实现。

覆盖验收清单里可在无 MySQL / 无账号服务环境下验证的部分：
  建群（群 + OWNER + pref.lastGroupID + 审计）、重复群编码 409、成员添加的账号校验、
  非成员/跨群统一 403、非管理员 403、OWNER 不可移除、成员角色改与审计、
  群主转让后 owner 唯一、群停用 403 GROUP_DISABLED、偏好校验、审计 detailJson 可解析。
"""

from __future__ import annotations

import json
from contextlib import contextmanager

import pytest

from common import mysqlCommon
from common.securityCommon import create_access_token
from main.deps import CurrentUser, require_system_admin
from processor import groupService, accountService
from tools import bootstrapGroup

ALICE = "13800000001"
BOB = "13800000002"
CAROL = "13800000003"
DAVE = "13800000004"
ERIN = "13800000005"
FRANK = "13800000006"
UNKNOWN_ACCOUNT = "13999999999"

NICKNAMES = {
    ALICE: "老 Alice",
    BOB: "老 Bob",
    CAROL: "老 Carol",
    DAVE: "老 Dave",
    ERIN: "老 Erin",
    FRANK: "系统管理员",
}


class FakeGroupStore:
    """内存版群域表：方法名/签名与 common/mysqlCommon.py 的手写查询区一致。"""

    def __init__(self) -> None:
        self.groups: dict[int, dict] = {}
        self.members: dict[int, dict] = {}
        self.prefs: dict[str, dict] = {}
        self.users: dict[str, dict] = {}
        self.audits: list[dict] = []
        self.accounts: set[str] = set()
        self._groupSeq = 0
        self._memberSeq = 0
        self._prefSeq = 0

    # ---------- 事务 ----------

    @contextmanager
    def transaction(self):
        snapshot = self._snapshot()
        try:
            yield self
        except Exception:
            self.groups = snapshot["groups"]
            self.members = snapshot["members"]
            self.prefs = snapshot["prefs"]
            self.audits = snapshot["audits"]
            raise

    def _snapshot(self) -> dict:
        return {
            "groups": {key: dict(value) for key, value in self.groups.items()},
            "members": {key: dict(value) for key, value in self.members.items()},
            "prefs": {key: dict(value) for key, value in self.prefs.items()},
            "audits": [dict(item) for item in self.audits],
        }

    # ---------- 种子 ----------

    def addUser(self, loginID: str, activeFlag: str = "1") -> None:
        self.accounts.add(loginID)
        self.users[loginID] = {
            "loginID": loginID,
            "nickName": NICKNAMES.get(loginID, loginID),
            "avatarID": "",
            "roleName": "customer",
            "activeFlag": activeFlag,
            "delFlag": "0",
        }

    def addGroup(self, code: str, name: str, owner: str, members: list[tuple[str, str]],
                 status: str = "ENABLED") -> int:
        self._groupSeq += 1
        groupID = self._groupSeq
        self.groups[groupID] = {
            "recID": groupID,
            "groupCode": code,
            "groupName": name,
            "ownerLoginID": owner,
            "defaultRuleFamilyCode": "",
            "defaultSkinCode": "",
            "groupStatus": status,
            "sortOrder": 0,
            "delFlag": "0",
        }
        for loginID, role in members:
            self._insertMemberRow(groupID, loginID, role, "ACTIVE", "0")
        return groupID

    def _insertMemberRow(self, groupID: int, loginID: str, role: str,
                         status: str, delFlag: str) -> int:
        self._memberSeq += 1
        recID = self._memberSeq
        self.members[recID] = {
            "recID": recID,
            "groupMemberKey": f"{groupID}_{loginID}",
            "groupID": groupID,
            "loginID": loginID,
            "memberRole": role,
            "memberStatus": status,
            "joinedYMDHMS": "20261201090000",
            "delFlag": delFlag,
        }
        return recID

    def addPref(self, loginID: str, lastGroupID: int) -> None:
        self._prefSeq += 1
        self.prefs[loginID] = {
            "recID": self._prefSeq,
            "loginID": loginID,
            "lastGroupID": lastGroupID,
            "skinCode": "",
            "soundEnabledFlag": "1",
            "soundVolume": 70,
            "chatSoundFlag": "1",
            "cardSortMode": "rank",
            "delFlag": "0",
        }

    def groupID(self, code: str) -> int:
        for groupID, row in self.groups.items():
            if row["groupCode"] == code and row["delFlag"] == "0":
                return groupID
        raise AssertionError(f"群不存在: {code}")

    # ---------- pk_group ----------

    def query_pk_group_by_code(self, groupCode, includeDeleted=False):
        for row in self.groups.values():
            if row["groupCode"] == groupCode and (includeDeleted or row["delFlag"] == "0"):
                return dict(row)
        return {}

    def query_pk_group_by_id(self, groupID, includeDeleted=False):
        row = self.groups.get(mysqlCommon.toIntSafe(groupID))
        if not row or (not includeDeleted and row["delFlag"] != "0"):
            return {}
        return dict(row)

    def query_pk_group_list_by_login(self, loginID, limitNum=mysqlCommon._DEF_QUERY_LIMIT_MAX):
        result = []
        for row in self.groups.values():
            if row["delFlag"] != "0":
                continue
            member = self.query_pk_group_member(row["recID"], loginID)
            if not member:
                continue
            item = dict(row)
            item["memberRole"] = member["memberRole"]
            item["memberCount"] = self.count_pk_group_members(row["recID"])
            result.append(item)
        result.sort(key=lambda item: (item["sortOrder"], item["recID"]))
        return result[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def insert_pk_group(self, tableName, dataSet):
        self._groupSeq += 1
        row = {
            "recID": self._groupSeq,
            "groupCode": dataSet.get("groupCode", ""),
            "groupName": dataSet.get("groupName", ""),
            "ownerLoginID": dataSet.get("ownerLoginID", ""),
            "defaultRuleFamilyCode": dataSet.get("defaultRuleFamilyCode", ""),
            "defaultSkinCode": dataSet.get("defaultSkinCode", ""),
            "groupStatus": dataSet.get("groupStatus", "ENABLED"),
            "sortOrder": dataSet.get("sortOrder", 0),
            "delFlag": dataSet.get("delFlag", "0"),
        }
        if any(
            existing["groupCode"] == row["groupCode"]
            for existing in self.groups.values()
        ):
            return 0
        self.groups[row["recID"]] = row
        return row["recID"]

    def update_pk_group(self, tableName, recID, dataSet):
        row = self.groups.get(mysqlCommon.toIntSafe(recID))
        if row is None:
            return 0
        _applyPatch(row, dataSet)
        return 1

    # ---------- pk_group_member ----------

    def query_pk_group_member(self, groupID, loginID, includeDeleted=False):
        groupID = mysqlCommon.toIntSafe(groupID)
        if groupID <= 0 or not loginID:
            return {}
        for row in self.members.values():
            if row["groupID"] != groupID or row["loginID"] != loginID:
                continue
            if row["memberStatus"] != "ACTIVE":
                continue
            if not includeDeleted and row["delFlag"] != "0":
                continue
            return dict(row)
        return {}

    def query_pk_group_member_any(self, groupID, loginID):
        groupID = mysqlCommon.toIntSafe(groupID)
        for row in self.members.values():
            if row["groupID"] == groupID and row["loginID"] == loginID:
                return dict(row)
        return {}

    def query_pk_group_member_list(self, groupID, limitNum=mysqlCommon._DEF_QUERY_LIMIT_MAX):
        groupID = mysqlCommon.toIntSafe(groupID)
        result = []
        for row in self.members.values():
            if row["groupID"] != groupID or row["delFlag"] != "0":
                continue
            item = dict(row)
            item["nickName"] = self.users.get(row["loginID"], {}).get("nickName", "")
            item["avatarID"] = self.users.get(row["loginID"], {}).get("avatarID", "")
            result.append(item)
        result.sort(key=lambda item: item["recID"])
        return result[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def count_pk_group_members(self, groupID):
        groupID = mysqlCommon.toIntSafe(groupID)
        return len(
            [
                row
                for row in self.members.values()
                if row["groupID"] == groupID
                and row["memberStatus"] == "ACTIVE"
                and row["delFlag"] == "0"
            ]
        )

    def insert_pk_group_member(self, tableName, dataSet):
        groupID = mysqlCommon.toIntSafe(dataSet.get("groupID"))
        loginID = dataSet.get("loginID", "")
        if self.query_pk_group_member_any(groupID, loginID):
            return 0
        recID = self._insertMemberRow(
            groupID,
            loginID,
            dataSet.get("memberRole", "MEMBER"),
            dataSet.get("memberStatus", "ACTIVE"),
            dataSet.get("delFlag", "0"),
        )
        self.members[recID]["joinedYMDHMS"] = dataSet.get("joinedYMDHMS", "")
        return recID

    def update_pk_group_member(self, tableName, recID, dataSet):
        row = self.members.get(mysqlCommon.toIntSafe(recID))
        if row is None:
            return 0
        _applyPatch(row, dataSet)
        return 1

    # ---------- pk_user_pref ----------

    def query_pk_user_pref(self, loginID):
        row = self.prefs.get(loginID)
        return dict(row) if row else {}

    def insert_pk_user_pref(self, tableName, dataSet):
        loginID = dataSet.get("loginID", "")
        if loginID in self.prefs:
            return 0
        self._prefSeq += 1
        self.prefs[loginID] = {
            "recID": self._prefSeq,
            "loginID": loginID,
            "lastGroupID": mysqlCommon.toIntSafe(dataSet.get("lastGroupID")),
            "skinCode": dataSet.get("skinCode", ""),
            "soundEnabledFlag": dataSet.get("soundEnabledFlag", "1"),
            "soundVolume": mysqlCommon.toIntSafe(dataSet.get("soundVolume"), 70),
            "chatSoundFlag": dataSet.get("chatSoundFlag", "1"),
            "cardSortMode": dataSet.get("cardSortMode", "rank"),
            "delFlag": dataSet.get("delFlag", "0"),
        }
        return self._prefSeq

    def update_pk_user_pref(self, tableName, recID, dataSet):
        for row in self.prefs.values():
            if row["recID"] == mysqlCommon.toIntSafe(recID):
                _applyPatch(row, dataSet)
                return 1
        return 0

    # ---------- pk_audit_log ----------

    def insert_pk_audit_log(self, tableName, dataSet):
        record = dict(dataSet)
        record["detailJson"] = record.get("detailJson") or {}
        self.audits.append(record)
        return 1

    # ---------- USER_BASIC ----------

    def queryUserBasic(self, loginID="", **kwargs):
        row = self.users.get(loginID)
        return [dict(row)] if row else []

    def insertUserBasic(self, loginID, dataSet):
        row = dict(dataSet)
        row["loginID"] = loginID
        self.users[loginID] = row
        return 1

    def updateUserBasic(self, loginID, dataSet):
        row = self.users.get(loginID)
        if row is None:
            return 0
        _applyPatch(row, dataSet)
        return 1


def _applyPatch(row: dict, dataSet: dict) -> None:
    """模拟生成版 update_*：字符串空值跳过，数值/布尔照写。"""
    for key, value in dataSet.items():
        if isinstance(value, bool) or isinstance(value, int):
            row[key] = value
        elif value:
            row[key] = value


MYSQL_COMMON_PATCHES = (
    "transaction",
    "query_pk_group_by_code",
    "query_pk_group_by_id",
    "query_pk_group_list_by_login",
    "query_pk_group_member",
    "query_pk_group_member_any",
    "query_pk_group_member_list",
    "count_pk_group_members",
    "insert_pk_group",
    "update_pk_group",
    "insert_pk_group_member",
    "update_pk_group_member",
    "query_pk_user_pref",
    "insert_pk_user_pref",
    "update_pk_user_pref",
    "insert_pk_audit_log",
    "queryUserBasic",
    "insertUserBasic",
    "updateUserBasic",
)


@pytest.fixture
def store(monkeypatch):
    fake = FakeGroupStore()
    for loginID in (ALICE, BOB, CAROL, DAVE, ERIN, FRANK):
        fake.addUser(loginID)
    fake.addGroup("alpha", "周末牌局", ALICE, [(ALICE, "OWNER"), (BOB, "ADMIN"), (CAROL, "MEMBER")])
    fake.addGroup("beta", "邻居牌局", DAVE, [(DAVE, "OWNER")])
    fake.addGroup("gamma", "已停用群", ALICE, [(ALICE, "OWNER")], status="DISABLED")
    fake.addPref(ALICE, fake.groupID("alpha"))

    for name in MYSQL_COMMON_PATCHES:
        monkeypatch.setattr(mysqlCommon, name, getattr(fake, name))
    monkeypatch.setattr(
        groupService.accountClient,
        "chkUserExistEx",
        lambda loginID: (loginID in fake.accounts, "B0"),
    )
    return fake


def _headers(loginID: str, role: str = "member") -> dict:
    return {"Authorization": f"Bearer {create_access_token(loginID, role)}"}


def _audits(store: FakeGroupStore, actionCode: str) -> list[dict]:
    return [item for item in store.audits if item["actionCode"] == actionCode]


# ---------------------------------------------------------------- 建群


def test_create_group_writes_group_owner_member_pref_and_audit(store, client):
    resp = client.post(
        "/api/groups",
        json={"group_name": "新牌局"},
        headers=_headers(ERIN),
    )
    assert resp.status_code == 200, resp.text
    group = resp.json()["group"]

    assert group["group_name"] == "新牌局"
    assert group["owner_login_id"] == ERIN
    assert group["my_role"] == "OWNER"
    assert group["group_status"] == "ENABLED"
    assert group["member_count"] == 1
    assert len(group["group_code"]) >= 2

    groupID = group["rec_id"]
    memberRow = store.query_pk_group_member(groupID, ERIN)
    assert memberRow["memberRole"] == "OWNER"
    assert memberRow["memberStatus"] == "ACTIVE"
    assert store.prefs[ERIN]["lastGroupID"] == groupID

    createAudits = _audits(store, "GROUP_CREATE")
    assert len(createAudits) == 1
    assert createAudits[0]["groupID"] == groupID
    assert createAudits[0]["operatorLoginID"] == ERIN
    assert createAudits[0]["detailJson"]["groupCode"] == group["group_code"]
    assert json.loads(json.dumps(createAudits[0]["detailJson"]))["groupName"] == "新牌局"

    # 我的群列表立即可见
    listed = client.get("/api/groups", headers=_headers(ERIN)).json()["groups"]
    assert [item["group_code"] for item in listed] == [group["group_code"]]


def test_create_group_updates_existing_pref(store, client):
    resp = client.post(
        "/api/groups",
        json={"group_name": "第二群", "group_code": "second"},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text
    groupID = resp.json()["group"]["rec_id"]

    assert store.prefs[ALICE]["lastGroupID"] == groupID
    assert store.query_pk_group_by_id(groupID)["groupCode"] == "second"
    # 旧群仍在，成员关系不受影响
    assert store.query_pk_group_member(store.groupID("alpha"), ALICE)["memberRole"] == "OWNER"


def test_duplicate_group_code_conflicts(store, client):
    resp = client.post(
        "/api/groups",
        json={"group_name": "重名群", "group_code": "alpha"},
        headers=_headers(DAVE),
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == "GROUP_CODE_EXISTS"
    assert len([row for row in store.groups.values() if row["groupCode"] == "alpha"]) == 1


def test_invalid_group_code_rejected(store, client):
    resp = client.post(
        "/api/groups",
        json={"group_name": "非法编码", "group_code": "Bad-Code"},
        headers=_headers(DAVE),
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "GROUP_CODE_INVALID"


# ---------------------------------------------------------------- 成员增删改


def test_add_member_requires_account_and_rejects_duplicate(store, client):
    missing = client.post(
        "/api/groups/alpha/members",
        json={"login_id": UNKNOWN_ACCOUNT},
        headers=_headers(ALICE),
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "ACCOUNT_USER_NOT_FOUND"

    added = client.post(
        "/api/groups/alpha/members",
        json={"login_id": ERIN, "member_role": "MEMBER"},
        headers=_headers(ALICE),
    )
    assert added.status_code == 200, added.text
    assert added.json()["member"]["member_role"] == "MEMBER"
    assert added.json()["member"]["nick_name"] == NICKNAMES[ERIN]

    duplicate = client.post(
        "/api/groups/alpha/members",
        json={"login_id": ERIN},
        headers=_headers(ALICE),
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["code"] == "MEMBER_ALREADY_EXISTS"

    members = client.get(
        "/api/groups/alpha/members", headers=_headers(CAROL)
    ).json()["members"]
    assert {item["login_id"] for item in members} == {ALICE, BOB, CAROL, ERIN}

    addAudits = _audits(store, "MEMBER_ADD")
    assert len(addAudits) == 1
    assert addAudits[0]["targetID"] == ERIN
    assert addAudits[0]["detailJson"]["memberRole"] == "MEMBER"


def test_account_service_offline_blocks_add(store, client, monkeypatch):
    monkeypatch.setattr(
        groupService.accountClient,
        "chkUserExistEx",
        lambda loginID: (False, "CI"),
    )
    resp = client.post(
        "/api/groups/alpha/members",
        json={"login_id": ERIN},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 503
    assert resp.json()["code"] == "ACCOUNT_SERVICE_UNAVAILABLE"
    assert store.query_pk_group_member(store.groupID("alpha"), ERIN) == {}


def test_member_cannot_manage_and_owner_cannot_be_removed(store, client):
    denied = client.post(
        "/api/groups/alpha/members",
        json={"login_id": ERIN},
        headers=_headers(CAROL),
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "NOT_GROUP_ADMIN"

    deniedDelete = client.delete(
        "/api/groups/alpha/members/erin", headers=_headers(CAROL)
    )
    assert deniedDelete.status_code == 403
    assert deniedDelete.json()["code"] == "NOT_GROUP_ADMIN"

    removeOwner = client.delete(
        f"/api/groups/alpha/members/{ALICE}", headers=_headers(BOB)
    )
    assert removeOwner.status_code == 400
    assert removeOwner.json()["code"] == "MEMBER_IS_OWNER"
    assert store.query_pk_group_member(store.groupID("alpha"), ALICE)["memberRole"] == "OWNER"


def test_remove_then_readd_member(store, client):
    removed = client.delete(f"/api/groups/alpha/members/{CAROL}", headers=_headers(BOB))
    assert removed.status_code == 200, removed.text
    assert removed.json() == {"ok": True}

    row = store.query_pk_group_member_any(store.groupID("alpha"), CAROL)
    assert row["memberStatus"] == "LEFT"
    assert row["delFlag"] == "1"
    assert store.query_pk_group_member(store.groupID("alpha"), CAROL) == {}

    readded = client.post(
        "/api/groups/alpha/members",
        json={"login_id": CAROL},
        headers=_headers(BOB),
    )
    assert readded.status_code == 200, readded.text
    assert store.query_pk_group_member(store.groupID("alpha"), CAROL)["memberStatus"] == "ACTIVE"

    removeAudits = _audits(store, "MEMBER_REMOVE")
    assert len(removeAudits) == 1
    assert removeAudits[0]["detailJson"]["loginID"] == CAROL


def test_update_member_role_and_status(store, client):
    promoted = client.patch(
        "/api/groups/alpha/members/" + CAROL,
        json={"member_role": "ADMIN"},
        headers=_headers(BOB),
    )
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["member"]["member_role"] == "ADMIN"

    disabled = client.patch(
        "/api/groups/alpha/members/" + ERIN,
        json={"member_status": "DISABLED"},
        headers=_headers(BOB),
    )
    assert disabled.status_code == 404
    assert disabled.json()["code"] == "MEMBER_NOT_FOUND"

    ownerPatch = client.patch(
        f"/api/groups/alpha/members/{ALICE}",
        json={"member_role": "MEMBER"},
        headers=_headers(BOB),
    )
    assert ownerPatch.status_code == 400
    assert ownerPatch.json()["code"] == "MEMBER_IS_OWNER"

    badRole = client.patch(
        f"/api/groups/alpha/members/{CAROL}",
        json={"member_role": "OWNER"},
        headers=_headers(BOB),
    )
    assert badRole.status_code == 400
    assert badRole.json()["code"] == "BAD_REQUEST"

    updateAudits = _audits(store, "MEMBER_UPDATE")
    assert len(updateAudits) == 1
    assert updateAudits[0]["detailJson"]["after"]["memberRole"] == "ADMIN"


def test_update_member_nick_name(store, client):
    renamed = client.patch(
        f"/api/groups/alpha/members/{CAROL}",
        json={"nick_name": "小卡的昵称"},
        headers=_headers(BOB),
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["member"]["nick_name"] == "小卡的昵称"
    assert store.users[CAROL]["nickName"] == "小卡的昵称"
    members = client.get(
        "/api/groups/alpha/members", headers=_headers(CAROL)
    ).json()["members"]
    assert next(item for item in members if item["login_id"] == CAROL)["nick_name"] == "小卡的昵称"

    # 群主昵称只有本人能改；管理员代改被拒
    denied = client.patch(
        f"/api/groups/alpha/members/{ALICE}",
        json={"nick_name": "被管理员改名"},
        headers=_headers(BOB),
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"

    selfRenamed = client.patch(
        f"/api/groups/alpha/members/{ALICE}",
        json={"nick_name": "群主自己改名"},
        headers=_headers(ALICE),
    )
    assert selfRenamed.status_code == 200, selfRenamed.text
    assert selfRenamed.json()["member"]["nick_name"] == "群主自己改名"

    invalid = client.patch(
        f"/api/groups/alpha/members/{CAROL}",
        json={"nick_name": "x" * 21},
        headers=_headers(BOB),
    )
    assert invalid.status_code == 400
    assert invalid.json()["code"] == "BAD_REQUEST"

    renameAudits = _audits(store, "MEMBER_UPDATE")
    assert renameAudits[0]["detailJson"]["before"]["nickName"] == NICKNAMES[CAROL]
    assert renameAudits[0]["detailJson"]["after"]["nickName"] == "小卡的昵称"


# ---------------------------------------------------------------- 群主转让


def test_transfer_owner_keeps_single_owner(store, client):
    groupID = store.groupID("alpha")

    denied = client.post(
        "/api/groups/alpha/transfer-owner",
        json={"login_id": BOB},
        headers=_headers(BOB),
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "FORBIDDEN"

    resp = client.post(
        "/api/groups/alpha/transfer-owner",
        json={"login_id": BOB},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text
    group = resp.json()["group"]
    assert group["owner_login_id"] == BOB
    assert group["my_role"] == "ADMIN"

    ownerRows = [
        row
        for row in store.members.values()
        if row["groupID"] == groupID and row["memberRole"] == "OWNER" and row["delFlag"] == "0"
    ]
    assert len(ownerRows) == 1
    assert ownerRows[0]["loginID"] == BOB
    assert store.query_pk_group_member(groupID, ALICE)["memberRole"] == "ADMIN"

    # 新群主获得管理权，原群主降级后仍可读
    assert (
        client.patch(
            "/api/groups/alpha", json={"group_name": "改名"}, headers=_headers(BOB)
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/groups/alpha/transfer-owner",
            json={"login_id": CAROL},
            headers=_headers(ALICE),
        ).status_code
        == 403
    )

    transferAudits = _audits(store, "OWNER_TRANSFER")
    assert len(transferAudits) == 1
    assert transferAudits[0]["detailJson"] == {
        "from": ALICE,
        "to": BOB,
        "demoted": [ALICE],
    }


def test_transfer_owner_rejects_non_member(store, client):
    resp = client.post(
        "/api/groups/alpha/transfer-owner",
        json={"login_id": ERIN},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 404
    assert resp.json()["code"] == "MEMBER_NOT_FOUND"


# ---------------------------------------------------------------- 隔离矩阵


def test_non_member_cross_group_and_missing_group_share_one_error(store, client):
    outsider = client.get("/api/groups/alpha", headers=_headers(ERIN))
    assert outsider.status_code == 403
    assert outsider.json()["code"] == "NOT_GROUP_MEMBER"

    crossGroup = client.get("/api/groups/beta", headers=_headers(BOB))
    assert crossGroup.status_code == 403
    assert crossGroup.json()["code"] == "NOT_GROUP_MEMBER"

    missing = client.get("/api/groups/notexist", headers=_headers(BOB))
    assert missing.status_code == 403
    # 跨群与群不存在必须同码同文案，不能用来探测群是否存在
    assert missing.json() == crossGroup.json()


def test_member_view_matches_role(store, client):
    detail = client.get("/api/groups/alpha", headers=_headers(BOB)).json()
    assert detail["group"]["my_role"] == "ADMIN"
    assert detail["group"]["member_count"] == 3
    assert detail["viewer"] == {
        "group_id": store.groupID("alpha"),
        "group_code": "alpha",
        "member_role": "ADMIN",
        "can_manage": True,
    }

    memberView = client.get("/api/groups/alpha", headers=_headers(CAROL)).json()
    assert memberView["viewer"]["can_manage"] is False


def test_disabled_group_returns_group_disabled(store, client):
    resp = client.get("/api/groups/gamma", headers=_headers(ALICE))
    assert resp.status_code == 403
    assert resp.json()["code"] == "GROUP_DISABLED"


def test_group_update_permissions_and_audit(store, client):
    denied = client.patch(
        "/api/groups/alpha", json={"group_name": "被改"}, headers=_headers(CAROL)
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "NOT_GROUP_ADMIN"

    updated = client.patch(
        "/api/groups/alpha",
        json={"group_name": "周末牌局2", "default_rule_family_code": "shuangkou"},
        headers=_headers(BOB),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["group"]["group_name"] == "周末牌局2"
    assert updated.json()["group"]["default_rule_family_code"] == "shuangkou"

    updateAudits = _audits(store, "GROUP_UPDATE")
    assert len(updateAudits) == 1
    detail = updateAudits[0]["detailJson"]
    assert detail["changed"]["groupName"] == "周末牌局2"
    assert detail["before"]["groupName"] == "周末牌局"
    assert json.loads(json.dumps(detail))


def test_assert_member_is_scoped_by_group(store):
    assert groupService.assertMember(ALICE, store.groupID("alpha"))["memberRole"] == "OWNER"
    with pytest.raises(groupService.GroupServiceError) as excinfo:
        groupService.assertMember(ALICE, store.groupID("beta"))
    assert excinfo.value.code == "NOT_GROUP_MEMBER"


# ---------------------------------------------------------------- 偏好


def test_prefs_defaults_validation_and_switch(store, client):
    defaults = client.get("/api/prefs", headers=_headers(FRANK)).json()["prefs"]
    assert defaults == {
        "last_group_id": None,
        "skin_code": "",
        "sound_enabled": True,
        "sound_volume": 70,
        "chat_sound": True,
        "card_sort_mode": "rank",
    }

    volume = client.patch("/api/prefs", json={"sound_volume": 120}, headers=_headers(FRANK))
    assert volume.status_code == 400
    assert volume.json()["code"] == "PREF_VOLUME_INVALID"

    sortMode = client.patch(
        "/api/prefs", json={"card_sort_mode": "random"}, headers=_headers(FRANK)
    )
    assert sortMode.status_code == 400
    assert sortMode.json()["code"] == "PREF_SORT_MODE_INVALID"

    crossGroup = client.patch(
        "/api/prefs",
        json={"last_group_id": store.groupID("beta")},
        headers=_headers(FRANK),
    )
    assert crossGroup.status_code == 403
    assert crossGroup.json()["code"] == "NOT_GROUP_MEMBER"

    updated = client.patch(
        "/api/prefs",
        json={
            "last_group_id": store.groupID("alpha"),
            "sound_volume": 30,
            "card_sort_mode": "suit",
            "sound_enabled": False,
        },
        headers=_headers(CAROL),
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()["prefs"]
    assert body["last_group_id"] == store.groupID("alpha")
    assert body["sound_volume"] == 30
    assert body["card_sort_mode"] == "suit"
    assert body["sound_enabled"] is False
    assert store.prefs[CAROL]["lastGroupID"] == store.groupID("alpha")


def test_require_system_admin_rejects_member():
    member = CurrentUser(
        login_id=FRANK,
        role="member",
        role_name="customer",
        nick_name="系统管理员",
        avatar_id="",
        active_flag="1",
    )
    with pytest.raises(accountService.AccountServiceError) as excinfo:
        require_system_admin(member)
    assert excinfo.value.code == "FORBIDDEN"


# ---------------------------------------------------------------- bootstrapGroup 校验


def test_bootstrap_owner_consistency_check_and_repair(store):
    groupID = store.groupID("alpha")
    groupRow = store.query_pk_group_by_id(groupID)

    ok, note = bootstrapGroup.checkOwnerMember(groupRow, ALICE)
    assert ok and note == "ok"

    # 群主字段与 --owner 不一致：视为数据损坏，不自动改
    ok, note = bootstrapGroup.checkOwnerMember(groupRow, BOB)
    assert not ok and ALICE in note

    # OWNER 成员行被误降级：报 missing，修复后恢复唯一 OWNER
    aliceRow = store.query_pk_group_member(groupID, ALICE)
    store.members[aliceRow["recID"]]["memberRole"] = "MEMBER"
    ok, note = bootstrapGroup.checkOwnerMember(groupRow, ALICE)
    assert not ok and note == "missing"

    assert bootstrapGroup.repairOwnerMember(groupRow, ALICE) is True
    ok, _ = bootstrapGroup.checkOwnerMember(groupRow, ALICE)
    assert ok
    assert store.query_pk_group_member(groupID, ALICE)["memberRole"] == "OWNER"

    # 出现两个 OWNER 行：owner 不唯一，工具拒绝继续
    store._insertMemberRow(groupID, BOB, "OWNER", "ACTIVE", "0")
    ok, note = bootstrapGroup.checkOwnerMember(groupRow, ALICE)
    assert not ok and "不唯一" in note

