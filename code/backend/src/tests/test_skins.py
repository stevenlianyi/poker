"""S13 皮肤清单与资源映射用例（04 §8 #38–#39、05 §5）。

覆盖验收清单里可在无 MySQL / 无账号服务环境验证的部分：
  - `GET /api/skins` 返回内置皮肤、`fallback` 与 56 条固定 URL；
  - `ETag` 生效（二次请求 `If-None-Match` → 304 且无响应体）；
  - 管理页权限：群主/管理员/系统管理员可读，普通成员 403；
  - manifest 只对登录用户可见，跨群皮肤与未知编码一律 404；
  - 资源路径固定为 `/pokerapp/cards/cc0-classic/{key}.svg`，不接受用户输入路径。

`mysqlCommon` 用内存假表（方法名/签名与手写查询区一致），账号服务不参与本域。
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from common import mysqlCommon
from common.securityCommon import create_access_token
from processor import skinService

ALICE = "13800000001"
BOB = "13800000002"
CAROL = "13800000003"
DAVE = "13800000004"
SYS = "13800000009"

NICKNAMES = {ALICE: "老 Alice", BOB: "老 Bob", CAROL: "老 Carol", DAVE: "老 Dave", SYS: "系统管理员"}


class FakeSkinStore:
    """内存版皮肤域表：只实现本域读路径用到的方法。"""

    def __init__(self) -> None:
        self.users: dict[str, dict] = {}
        self.groups: dict[int, dict] = {}
        self.members: dict[int, dict] = {}
        self.prefs: dict[str, dict] = {}
        self.skins: dict[int, dict] = {}
        self.assets: dict[int, dict] = {}
        self._groupSeq = 0
        self._memberSeq = 0
        self._prefSeq = 0
        self._skinSeq = 0
        self._assetSeq = 0

    # ---------- 种子 ----------

    def addUser(self, loginID: str) -> None:
        self.users[loginID] = {
            "loginID": loginID,
            "nickName": NICKNAMES.get(loginID, loginID),
            "avatarID": "",
            "roleName": "customer",
            "activeFlag": "1",
            "delFlag": "0",
        }

    def addGroup(self, code: str, name: str, owner: str, members: list[tuple[str, str]]) -> int:
        self._groupSeq += 1
        groupID = self._groupSeq
        self.groups[groupID] = {
            "recID": groupID,
            "groupCode": code,
            "groupName": name,
            "ownerLoginID": owner,
            "defaultRuleFamilyCode": "",
            "defaultSkinCode": "",
            "groupStatus": "ENABLED",
            "sortOrder": 0,
            "delFlag": "0",
        }
        for loginID, role in members:
            self._memberSeq += 1
            self.members[self._memberSeq] = {
                "recID": self._memberSeq,
                "groupID": groupID,
                "loginID": loginID,
                "memberRole": role,
                "memberStatus": "ACTIVE",
                "delFlag": "0",
            }
        return groupID

    def addPref(self, loginID: str, lastGroupID: int) -> None:
        self._prefSeq += 1
        self.prefs[loginID] = {
            "recID": self._prefSeq,
            "loginID": loginID,
            "lastGroupID": lastGroupID,
            "delFlag": "0",
        }

    def addSkin(self, skinCode: str, groupID: int, name: str, *, status: str = "ENABLED") -> int:
        self._skinSeq += 1
        skinID = self._skinSeq
        self.skins[skinID] = {
            "recID": skinID,
            "skinCode": skinCode,
            "skinName": name,
            "groupID": groupID,
            "previewFileID": f"cards/{skinCode}/BACK_BLUE.svg",
            "cardAspect": 0.7143,
            "defaultFlag": "1" if groupID == 0 else "0",
            "skinStatus": status,
            "sortOrder": 10 * skinID,
            "ownerLoginID": None,
            "delFlag": "0",
        }
        return skinID

    def addAsset(self, skinID: int, cardKey: str, fileID: str, sortOrder: int) -> None:
        self._assetSeq += 1
        self.assets[self._assetSeq] = {
            "recID": self._assetSeq,
            "skinID": skinID,
            "groupID": int(self.skins[skinID]["groupID"]),
            "cardKey": cardKey,
            "fileID": fileID,
            "width": 1500,
            "height": 2100,
            "fileSize": 0,
            "sortOrder": sortOrder,
            "delFlag": "0",
        }

    def groupID(self, code: str) -> int:
        for groupID, row in self.groups.items():
            if row["groupCode"] == code:
                return groupID
        raise AssertionError(f"群不存在: {code}")

    def seedBuiltinSkin(self) -> int:
        skinID = self.addSkin(skinService.BUILTIN_SKIN_CODE, 0, "CC0 经典")
        for sortOrder, cardKey in enumerate(skinService.CARD_KEYS, start=1):
            self.addAsset(
                skinID,
                cardKey,
                f"cards/{skinService.BUILTIN_SKIN_CODE}/{cardKey}.svg",
                sortOrder,
            )
        return skinID

    # ---------- pk_skin / pk_skin_asset ----------

    def query_pk_skin_by_code(self, skinCode, includeDeleted = False):
        for row in self.skins.values():
            if row["skinCode"] == skinCode and (includeDeleted or row["delFlag"] == "0"):
                return dict(row)
        return {}

    def query_pk_skin_list(self, groupID, limitNum = mysqlCommon._DEF_QUERY_LIMIT_MAX):
        groupID = mysqlCommon.toIntSafe(groupID)
        result = [
            dict(row)
            for row in self.skins.values()
            if row["groupID"] in (0, groupID)
            and row["skinStatus"] == "ENABLED"
            and row["delFlag"] == "0"
        ]
        result.sort(key=lambda item: (item["groupID"], item["sortOrder"], item["recID"]))
        return result[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def query_pk_skin_asset_list(self, skinID, limitNum = mysqlCommon._DEF_QUERY_LIMIT_MAX):
        skinID = mysqlCommon.toIntSafe(skinID)
        if skinID <= 0:
            return []
        result = [
            dict(row)
            for row in self.assets.values()
            if row["skinID"] == skinID and row["delFlag"] == "0"
        ]
        result.sort(key=lambda item: (item["sortOrder"], item["recID"]))
        return result[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    # ---------- pk_group / pk_group_member / pk_user_pref ----------

    def query_pk_group_by_code(self, groupCode, includeDeleted = False):
        for row in self.groups.values():
            if row["groupCode"] == groupCode and (includeDeleted or row["delFlag"] == "0"):
                return dict(row)
        return {}

    def query_pk_group_by_id(self, groupID, includeDeleted = False):
        row = self.groups.get(mysqlCommon.toIntSafe(groupID))
        if not row or (not includeDeleted and row["delFlag"] != "0"):
            return {}
        return dict(row)

    def query_pk_group_member(self, groupID, loginID, includeDeleted = False):
        groupID = mysqlCommon.toIntSafe(groupID)
        if groupID <= 0 or not loginID:
            return {}
        for row in self.members.values():
            if (
                row["groupID"] == groupID
                and row["loginID"] == loginID
                and row["memberStatus"] == "ACTIVE"
                and (includeDeleted or row["delFlag"] == "0")
            ):
                return dict(row)
        return {}

    def query_pk_group_list_by_login(self, loginID, limitNum = mysqlCommon._DEF_QUERY_LIMIT_MAX):
        result: list[dict[str, Any]] = []
        for row in self.groups.values():
            if row["delFlag"] != "0":
                continue
            member = self.query_pk_group_member(row["recID"], loginID)
            if not member:
                continue
            item = dict(row)
            item["memberRole"] = member["memberRole"]
            item["memberCount"] = 1
            result.append(item)
        result.sort(key=lambda item: (item["sortOrder"], item["recID"]))
        return result[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def query_pk_user_pref(self, loginID):
        row = self.prefs.get(loginID)
        return dict(row) if row else {}

    # ---------- USER_BASIC ----------

    def queryUserBasic(self, loginID = "", **kwargs):
        row = self.users.get(loginID)
        return [copy.deepcopy(row)] if row else []


MYSQL_COMMON_PATCHES = (
    "queryUserBasic",
    "query_pk_group_by_code",
    "query_pk_group_by_id",
    "query_pk_group_member",
    "query_pk_group_list_by_login",
    "query_pk_user_pref",
    "query_pk_skin_by_code",
    "query_pk_skin_list",
    "query_pk_skin_asset_list",
)


@pytest.fixture
def store(monkeypatch):
    fake = FakeSkinStore()
    for loginID in (ALICE, BOB, CAROL, DAVE, SYS):
        fake.addUser(loginID)
    fake.addGroup(
        "alpha", "周末牌局", ALICE, [(ALICE, "OWNER"), (BOB, "ADMIN"), (CAROL, "MEMBER")]
    )
    betaID = fake.addGroup("beta", "邻居牌局", DAVE, [(DAVE, "OWNER")])
    fake.addPref(ALICE, fake.groupID("alpha"))
    fake.addPref(BOB, fake.groupID("alpha"))
    fake.addPref(CAROL, fake.groupID("alpha"))
    fake.addPref(DAVE, betaID)
    fake.seedBuiltinSkin()
    # 群自定义皮肤（本期不开放上传，只验证隔离口径）
    betaSkinID = fake.addSkin("beta-skin", betaID, "邻居牌面")
    fake.addAsset(betaSkinID, "SA", "cards/beta-skin/SA.svg", 1)

    for name in MYSQL_COMMON_PATCHES:
        monkeypatch.setattr(mysqlCommon, name, getattr(fake, name))
    return fake


def _headers(loginID: str, role: str = "member") -> dict:
    return {"Authorization": f"Bearer {create_access_token(loginID, role)}"}


# ================================================================ 清单


def test_list_returns_builtin_skin_and_fallback(store, client):
    resp = client.get("/api/skins?group_code=alpha", headers=_headers(ALICE))
    assert resp.status_code == 200

    body = resp.json()
    assert body["fallback"] == skinService.BUILTIN_SKIN_CODE
    assert len(body["skins"]) == 1

    skin = body["skins"][0]
    assert skin["skin_code"] == "cc0-classic"
    assert skin["builtin"] is True
    assert skin["group_id"] == 0
    assert skin["card_aspect"] == pytest.approx(0.7143)
    assert skin["asset_count"] == 56
    assert skin["preview_url"] == "/pokerapp/cards/cc0-classic/BACK_BLUE.svg"


def test_list_assets_cover_all_fifty_six_keys_with_fixed_urls(store, client):
    skin = client.get("/api/skins?group_code=alpha", headers=_headers(ALICE)).json()["skins"][0]
    assets = skin["assets"]

    assert list(assets) == list(skinService.CARD_KEYS)
    assert len(assets) == 56
    for key, url in assets.items():
        assert url == f"/pokerapp/cards/cc0-classic/{key}.svg"
        assert url.startswith("/pokerapp/cards/cc0-classic/")
        assert url.endswith(".svg")


def test_second_request_with_etag_returns_304(store, client):
    first = client.get("/api/skins?group_code=alpha", headers=_headers(ALICE))
    etag = first.headers.get("etag", "")
    assert etag.startswith('"') and etag.endswith('"')
    assert len(etag) == 10  # 引号 + 8 位内容哈希

    second = client.get(
        "/api/skins?group_code=alpha",
        headers={**_headers(ALICE), "If-None-Match": etag},
    )
    assert second.status_code == 304
    assert second.content == b""
    assert second.headers.get("etag") == etag


def test_etag_matches_tolerates_weak_and_list_forms():
    etag = '"abcd1234"'
    assert skinService.etagMatches(etag, etag) is True
    assert skinService.etagMatches('W/"abcd1234"', etag) is True
    assert skinService.etagMatches('"00000000", "abcd1234"', etag) is True
    assert skinService.etagMatches("*", etag) is True
    assert skinService.etagMatches('"00000000"', etag) is False
    assert skinService.etagMatches("", etag) is False


def test_asset_url_rejects_untrusted_paths():
    """硬约束：文件名与路径固定，不接受用户输入路径。"""
    assert skinService.assetUrl("SA") == "/pokerapp/cards/cc0-classic/SA.svg"
    assert skinService.assetUrl("SA", "cc0-classic") == "/pokerapp/cards/cc0-classic/SA.svg"
    assert skinService.assetUrl("../../etc/passwd") == ""
    assert skinService.assetUrl("SA", "../evil") == ""
    assert skinService.assetUrl("SA", "cc0/classic") == ""


# ================================================================ 权限


def test_owner_and_admin_can_read_but_member_gets_403(store, client):
    assert client.get("/api/skins?group_code=alpha", headers=_headers(ALICE)).status_code == 200
    assert client.get("/api/skins?group_code=alpha", headers=_headers(BOB)).status_code == 200

    denied = client.get("/api/skins?group_code=alpha", headers=_headers(CAROL))
    assert denied.status_code == 403
    assert denied.json()["code"] == "NOT_GROUP_ADMIN"


def test_system_admin_without_group_sees_builtin_only(store, client):
    resp = client.get("/api/skins", headers=_headers(SYS, "admin"))
    assert resp.status_code == 200

    body = resp.json()
    assert [skin["skin_code"] for skin in body["skins"]] == ["cc0-classic"]
    assert body["fallback"] == "cc0-classic"


def test_list_rejects_unknown_group(store, client):
    resp = client.get("/api/skins?group_code=nope", headers=_headers(ALICE))
    assert resp.status_code == 403
    assert resp.json()["code"] == "NOT_GROUP_MEMBER"


# ================================================================ manifest


def test_manifest_has_etag_and_all_assets(store, client):
    first = client.get("/api/skins/cc0-classic/manifest", headers=_headers(ALICE))
    assert first.status_code == 200

    body = first.json()
    assert body["skin_code"] == "cc0-classic"
    assert body["card_aspect"] == pytest.approx(0.7143)
    assert body["fallback"] == "cc0-classic"
    assert len(body["assets"]) == 56
    assert body["assets"]["JOKER_BIG"] == "/pokerapp/cards/cc0-classic/JOKER_BIG.svg"
    assert first.headers["cache-control"] == "public, max-age=86400"

    second = client.get(
        "/api/skins/cc0-classic/manifest",
        headers={**_headers(ALICE), "If-None-Match": first.headers["etag"]},
    )
    assert second.status_code == 304
    assert second.content == b""


def test_manifest_unknown_skin_is_404(store, client):
    for code in ("nope", "CC0-Classic!", "cc0_classic"):
        resp = client.get(f"/api/skins/{code}/manifest", headers=_headers(ALICE))
        assert resp.status_code == 404
        assert resp.json()["code"] == "SKIN_NOT_FOUND"


def test_cross_group_skin_is_hidden_from_other_groups(store, client):
    hidden = client.get("/api/skins/beta-skin/manifest", headers=_headers(ALICE))
    assert hidden.status_code == 404
    assert hidden.json()["code"] == "SKIN_NOT_FOUND"

    visible = client.get("/api/skins/beta-skin/manifest", headers=_headers(DAVE))
    assert visible.status_code == 200
    assert visible.json()["assets"]["SA"] == "/pokerapp/cards/beta-skin/SA.svg"


def test_manifest_requires_login(store, client):
    resp = client.get("/api/skins/cc0-classic/manifest")
    assert resp.status_code == 401
