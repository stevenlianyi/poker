"""S5 规则族、模板与快照用例（03 §2–§6、04 §5）。

覆盖验收清单里可在无 MySQL / 无账号服务环境验证的部分：
三族 capability 自检与参数矩阵、预置只读与复制、未知字段、上下界、限时独立校验、
跨群隔离、快照冻结（改模板不影响已生成快照）与预置模板逐字段校对。

`mysqlCommon` 用内存假表（方法名/签名与手写查询区一致），账号服务不参与本域。
"""

from __future__ import annotations

import copy
import json
from contextlib import contextmanager

import pytest

from common import mysqlCommon
from common.securityCommon import create_access_token
from game.families import base, registry
from processor import ruleService
from tools import seedPresets

ALICE = "13800000001"
BOB = "13800000002"
CAROL = "13800000003"
DAVE = "13800000004"

NICKNAMES = {ALICE: "老 Alice", BOB: "老 Bob", CAROL: "老 Carol", DAVE: "老 Dave"}

FROZEN_AT = "20261212193000"


class FakeRuleStore:
    """内存版规则域表：方法名/签名与 `common/mysqlCommon.py` 手写查询区一致。"""

    def __init__(self) -> None:
        self.families: dict[int, dict] = {}
        self.templates: dict[int, dict] = {}
        self.groups: dict[int, dict] = {}
        self.members: dict[int, dict] = {}
        self.prefs: dict[str, dict] = {}
        self.users: dict[str, dict] = {}
        self.audits: list[dict] = []
        self._familySeq = 0
        self._templateSeq = 0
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
            self.templates = snapshot["templates"]
            self.audits = snapshot["audits"]
            raise

    def _snapshot(self) -> dict:
        return {
            "templates": {key: dict(value) for key, value in self.templates.items()},
            "audits": [dict(item) for item in self.audits],
        }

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
                "joinedYMDHMS": "20261201090000",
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

    def groupID(self, code: str) -> int:
        for groupID, row in self.groups.items():
            if row["groupCode"] == code:
                return groupID
        raise AssertionError(f"群不存在: {code}")

    def seedFamilies(self) -> None:
        for plugin in registry.listFamilies():
            self._familySeq += 1
            self.families[self._familySeq] = {
                "recID": self._familySeq,
                "ruleFamilyCode": plugin.family_code,
                "ruleFamilyName": plugin.display_name,
                "engineCode": plugin.engine_code,
                "deckSetCode": plugin.deck_set_code,
                "capabilityJson": copy.deepcopy(plugin.capability),
                "ruleFamilyStatus": "ENABLED",
                "sortOrder": plugin.sort_order,
                "memo": plugin.memo,
                "delFlag": "0",
            }

    def seedPresetTemplates(self) -> None:
        for row in seedPresets.RULE_TEMPLATE_ROWS:
            self._templateSeq += 1
            self.templates[self._templateSeq] = {
                "recID": self._templateSeq,
                "templateCode": row["templateCode"],
                "groupID": 0,
                "ruleFamilyCode": row["ruleFamilyCode"],
                "templateName": row["templateName"],
                "description": row["description"],
                "configJson": copy.deepcopy(row["configJson"]),
                "presetFlag": "1",
                "ownerLoginID": "",
                "activeFlag": "1",
                "sortOrder": row["sortOrder"],
                "regYMDHMS": "20261201090000",
                "modifyYMDHMS": "",
                "delFlag": "0",
            }

    def addTemplate(self, groupID: int, familyCode: str, name: str, config: dict,
                    owner: str) -> int:
        self._templateSeq += 1
        recID = self._templateSeq
        self.templates[recID] = {
            "recID": recID,
            "templateCode": f"{familyCode}_g{groupID}_{recID}",
            "groupID": groupID,
            "ruleFamilyCode": familyCode,
            "templateName": name,
            "description": "",
            "configJson": copy.deepcopy(config),
            "presetFlag": "0",
            "ownerLoginID": owner,
            "activeFlag": "1",
            "sortOrder": 100 + recID,
            "regYMDHMS": "20261201090000",
            "modifyYMDHMS": "",
            "delFlag": "0",
        }
        return recID

    def presetID(self, templateCode: str) -> int:
        for recID, row in self.templates.items():
            if row["templateCode"] == templateCode:
                return recID
        raise AssertionError(f"预置模板不存在: {templateCode}")

    # ---------- pk_rule_family ----------

    def query_pk_rule_family_list(self, limitNum=mysqlCommon._DEF_QUERY_LIMIT_MAX):
        rows = [dict(row) for row in self.families.values() if row["delFlag"] == "0"]
        rows.sort(key=lambda item: (item["sortOrder"], item["recID"]))
        return rows[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def query_pk_rule_family_by_code(self, ruleFamilyCode):
        for row in self.families.values():
            if row["ruleFamilyCode"] == ruleFamilyCode and row["delFlag"] == "0":
                return dict(row)
        return {}

    # ---------- pk_rule_template ----------

    def query_pk_rule_template_by_id(self, templateID, includeDeleted=False):
        row = self.templates.get(mysqlCommon.toIntSafe(templateID))
        if not row or (not includeDeleted and row["delFlag"] != "0"):
            return {}
        return copy.deepcopy(row)

    def query_pk_rule_template_list(self, groupID, ruleFamilyCode="",
                                    limitNum=mysqlCommon._DEF_QUERY_LIMIT_MAX):
        groupID = mysqlCommon.toIntSafe(groupID)
        code = str(ruleFamilyCode or "").strip()
        rows = [
            copy.deepcopy(row)
            for row in self.templates.values()
            if row["groupID"] in (0, groupID)
            and row["activeFlag"] == "1"
            and row["delFlag"] == "0"
            and (not code or row["ruleFamilyCode"] == code)
        ]
        rows.sort(key=lambda item: (item["groupID"], item["sortOrder"], item["recID"]))
        return rows[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def query_pk_rule_template_next_sort(self, groupID, ruleFamilyCode):
        sorts = [
            row["sortOrder"]
            for row in self.templates.values()
            if row["groupID"] == mysqlCommon.toIntSafe(groupID)
            and row["ruleFamilyCode"] == ruleFamilyCode
            and row["delFlag"] == "0"
        ]
        return (max(sorts) if sorts else 0) + 10

    def insert_pk_rule_template(self, tableName, dataSet):
        if any(row["templateCode"] == dataSet.get("templateCode") for row in self.templates.values()):
            return 0
        self._templateSeq += 1
        recID = self._templateSeq
        row = {
            "recID": recID,
            "templateCode": dataSet.get("templateCode", ""),
            "groupID": mysqlCommon.toIntSafe(dataSet.get("groupID")),
            "ruleFamilyCode": dataSet.get("ruleFamilyCode", ""),
            "templateName": dataSet.get("templateName", ""),
            "description": dataSet.get("description", ""),
            "configJson": copy.deepcopy(dataSet.get("configJson") or {}),
            "presetFlag": dataSet.get("presetFlag", "0"),
            "ownerLoginID": dataSet.get("ownerLoginID", ""),
            "activeFlag": dataSet.get("activeFlag", "1"),
            "sortOrder": mysqlCommon.toIntSafe(dataSet.get("sortOrder")),
            "regYMDHMS": dataSet.get("regYMDHMS", ""),
            "modifyYMDHMS": "",
            "delFlag": dataSet.get("delFlag", "0"),
        }
        self.templates[recID] = row
        return recID

    def update_pk_rule_template(self, tableName, recID, dataSet):
        row = self.templates.get(mysqlCommon.toIntSafe(recID))
        if row is None:
            return 0
        for key, value in dataSet.items():
            if isinstance(value, (bool, int)):
                row[key] = value
            elif value:
                row[key] = copy.deepcopy(value)
        return 1

    # ---------- pk_audit_log ----------

    def insert_pk_audit_log(self, tableName, dataSet):
        self.audits.append(copy.deepcopy(dataSet))
        return 1

    # ---------- pk_group / pk_group_member / pk_user_pref ----------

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

    def query_pk_group_member(self, groupID, loginID, includeDeleted=False):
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
            item["memberCount"] = 1
            result.append(item)
        result.sort(key=lambda item: (item["sortOrder"], item["recID"]))
        return result[: mysqlCommon.clampLimit(limitNum, maxNum=mysqlCommon._DEF_QUERY_LIMIT_MAX)]

    def query_pk_user_pref(self, loginID):
        row = self.prefs.get(loginID)
        return dict(row) if row else {}

    # ---------- USER_BASIC ----------

    def queryUserBasic(self, loginID="", **kwargs):
        row = self.users.get(loginID)
        return [dict(row)] if row else []


MYSQL_COMMON_PATCHES = (
    "transaction",
    "query_pk_rule_family_list",
    "query_pk_rule_family_by_code",
    "query_pk_rule_template_by_id",
    "query_pk_rule_template_list",
    "query_pk_rule_template_next_sort",
    "insert_pk_rule_template",
    "update_pk_rule_template",
    "insert_pk_audit_log",
    "query_pk_group_by_code",
    "query_pk_group_by_id",
    "query_pk_group_member",
    "query_pk_group_list_by_login",
    "query_pk_user_pref",
    "queryUserBasic",
)


@pytest.fixture
def store(monkeypatch):
    fake = FakeRuleStore()
    for loginID in (ALICE, BOB, CAROL, DAVE):
        fake.addUser(loginID)
    fake.addGroup("alpha", "周末牌局", ALICE, [(ALICE, "OWNER"), (BOB, "ADMIN"), (CAROL, "MEMBER")])
    fake.addGroup("beta", "邻居牌局", DAVE, [(DAVE, "OWNER")])
    fake.addPref(ALICE, fake.groupID("alpha"))
    fake.addPref(BOB, fake.groupID("alpha"))
    fake.addPref(CAROL, fake.groupID("alpha"))
    fake.addPref(DAVE, fake.groupID("beta"))
    fake.seedFamilies()
    fake.seedPresetTemplates()

    for name in MYSQL_COMMON_PATCHES:
        monkeypatch.setattr(mysqlCommon, name, getattr(fake, name))
    return fake


def _headers(loginID: str, role: str = "member") -> dict:
    return {"Authorization": f"Bearer {create_access_token(loginID, role)}"}


def _audits(store: FakeRuleStore, actionCode: str) -> list[dict]:
    return [item for item in store.audits if item["actionCode"] == actionCode]


def _snapshotText(snapshot: dict) -> str:
    """快照的字节级比较口径（键序无关，值必须完全一致）。"""
    return json.dumps(snapshot, sort_keys=True, ensure_ascii=False)


# ================================================================ capability


def test_registry_registers_three_families_in_frozen_order():
    plugins = registry.listFamilies()
    assert [item.family_code for item in plugins] == ["shuangkou", "gongzhu", "guandan"]
    assert [item.sort_order for item in plugins] == [10, 20, 30]
    assert [item.display_name for item in plugins] == ["升级(双扣)", "拱猪", "掼蛋"]
    # S8 拱猪、S10 升级(双扣)、S11 掼蛋：三族引擎全部接入后 ready 全为 true
    for plugin in plugins:
        assert plugin.ready is True
        ready, issues = registry.isReady(plugin.family_code)
        assert ready is True
        assert issues == []


def test_capability_has_exactly_seven_snake_case_keys():
    for plugin in registry.listFamilies():
        assert list(plugin.capability) == list(base.CAPABILITY_KEYS)
        assert set(plugin.capability) == set(base.CAPABILITY_KEYS)
        for key in plugin.capability:
            assert key.islower() and " " not in key


def test_switches_are_bool_params_and_nothing_else():
    for plugin in registry.listFamilies():
        boolKeys = {
            item["key"] for item in plugin.capability["params"] if item["type"] == "bool"
        }
        assert set(plugin.capability["switches"]) == boolKeys
        # turn_timeout 是 object 参数，不是开关（03 §2.4 注）
        assert "turn_timeout" not in plugin.capability["switches"]
        assert "turn_timeout" in {item["key"] for item in plugin.capability["params"]}


def test_param_specs_are_declared_with_scope_and_frozen_keys():
    for plugin in registry.listFamilies():
        for spec in plugin.params:
            assert spec["key"].islower()
            assert spec["type"] in base.PARAM_TYPES
            assert spec["scope"] in base.PARAM_SCOPES
            assert spec["label"]
        # capability 里不带 scope（plan/README 冻结的 7 个元素键）
        for spec in plugin.capability["params"]:
            assert set(spec) <= {"key", "type", "default", "allowed", "min", "max", "label"}
        roomKeys = [item["key"] for item in plugin.params if item["scope"] == "room"]
        assert roomKeys == ["decks", "turn_timeout"]
        assert plugin.paramSpec("decks")["scope"] == "room"


def test_deck_defaults_match_family_expectations():
    expected = {"shuangkou": 2, "gongzhu": 1, "guandan": 2}
    for plugin in registry.listFamilies():
        assert plugin.capability["decks"]["default"] == expected[plugin.family_code]
        assert plugin.paramSpec("decks")["default"] == expected[plugin.family_code]


def test_turn_timeout_thresholds_match_app_settings():
    from config import basicSettings

    assert base.TURN_TIMEOUT_MIN_SECONDS == basicSettings.TURN_TIMEOUT_MIN_SECONDS
    assert base.TURN_TIMEOUT_MAX_SECONDS == basicSettings.TURN_TIMEOUT_MAX_SECONDS


def test_preset_configs_match_plan_03_field_by_field():
    """03 §4 的三套预置逐字段校对（seedPresets 直接取这份声明）。"""
    expected = {
        "shuangkou_standard": {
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
        "gongzhu_2deck_1000": {
            "decks": 1,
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
        "guandan_standard": {
            "decks": 2,
            "players": 4,
            "level_start": 2,
            "ace_must_play": True,
            "pass_ace_requires": "not_last",
            "reset_after_three_ace_fail": True,
            "streak_bonus": False,
            "anti_tribute_mode": "two_big_jokers_total",
            "report_threshold": 10,
            "return_max": 10,
            "return_restriction": "any_under_10",
            "turn_timeout": {"enabled": False, "seconds": 0},
        },
    }
    actual = {
        preset.template_code: preset.config
        for plugin in registry.listFamilies()
        for preset in plugin.presets
    }
    assert actual == expected


def test_seed_presets_read_from_registry():
    """种子不再硬编码：族行与预置行都来自注册表（唯一来源）。"""
    families = {row[0]: row for row in seedPresets.RULE_FAMILY_ROWS}
    assert list(families) == ["shuangkou", "gongzhu", "guandan"]
    for code, (_, name, engineCode, deckSetCode, capability, sortOrder, memo) in families.items():
        plugin = registry.require(code)
        assert name == plugin.display_name
        assert engineCode == plugin.engine_code
        assert deckSetCode == plugin.deck_set_code
        assert capability == plugin.capability
        assert sortOrder == plugin.sort_order
        assert memo == plugin.memo

    templates = {row["templateCode"]: row for row in seedPresets.RULE_TEMPLATE_ROWS}
    assert list(templates) == ["shuangkou_standard", "gongzhu_2deck_1000", "guandan_standard"]
    for code, row in templates.items():
        plugin = registry.require(row["ruleFamilyCode"])
        preset = next(item for item in plugin.presets if item.template_code == code)
        assert row["configJson"] == preset.config
        assert row["templateName"] == preset.template_name


def test_check_capability_catches_declaration_drift():
    plugin = registry.require("shuangkou")
    broken = copy.deepcopy(plugin.capability)
    broken["switches"] = broken["switches"] + ["undeclared_switch"]
    issues = base.checkCapability(broken, plugin.params)
    assert any("未声明的开关" in item for item in issues)

    missing = copy.deepcopy(plugin.capability)
    missing.pop("scoring")
    assert any("缺字段" in item for item in base.checkCapability(missing, plugin.params))

    extra = copy.deepcopy(plugin.capability)
    extra["engine_hint"] = "x"
    assert any("未声明字段" in item for item in base.checkCapability(extra, plugin.params))

    badDefault = copy.deepcopy(plugin.capability)
    for spec in badDefault["params"]:
        if spec["key"] == "decks":
            spec["default"] = 9
    assert base.checkCapability(badDefault, plugin.params)


def test_check_capability_rejects_preset_with_unknown_param():
    plugin = registry.require("gongzhu")
    preset = base.PresetTemplate(
        template_code="bad_preset",
        template_name="坏预置",
        description="",
        config={"decks": 2, "foo": 1},
    )
    issues = base.checkPresetConfigs((preset,), plugin.params, plugin.conflicts)
    assert any("未声明参数" in item for item in issues)


# ================================================================ 族列表


def test_list_families_endpoint(store, client):
    resp = client.get("/api/rules/families", headers=_headers(ALICE))
    assert resp.status_code == 200, resp.text
    families = resp.json()["families"]
    assert [item["rule_family_code"] for item in families] == ["shuangkou", "gongzhu", "guandan"]
    for item in families:
        # S8/S10/S11 依次接入三族引擎 → 全部 ready=true
        assert item["ready"] is True
        assert set(item["capability"]) == set(base.CAPABILITY_KEYS)
        boolKeys = {
            spec["key"] for spec in item["capability"]["params"] if spec["type"] == "bool"
        }
        assert set(item["capability"]["switches"]) == boolKeys


# ================================================================ 参数矩阵

PARAM_MATRIX = [
    ("shuangkou", {"decks": 5}, "RULE_DECKS_INVALID"),
    ("shuangkou", {"players": 3}, "RULE_PLAYERS_INVALID"),
    ("shuangkou", {"level_start": 1}, "RULE_PARAM_VALUE_INVALID"),
    ("shuangkou", {"level_start": 15}, "RULE_PARAM_VALUE_INVALID"),
    ("shuangkou", {"max_consecutive_dealer": 6}, "RULE_PARAM_VALUE_INVALID"),
    ("shuangkou", {"max_consecutive_dealer": -1}, "RULE_PARAM_VALUE_INVALID"),
    ("shuangkou", {"decks": "2"}, "RULE_PARAM_VALUE_INVALID"),
    ("shuangkou", {"allow_counter": 0}, "RULE_PARAM_VALUE_INVALID"),
    ("shuangkou", {"allow_counter": "true"}, "RULE_PARAM_VALUE_INVALID"),
    ("shuangkou", {"unknown_switch": True}, "RULE_PARAM_UNKNOWN"),
    ("shuangkou", {"turnTimeout": {"enabled": False, "seconds": 0}}, "RULE_PARAM_UNKNOWN"),
    ("shuangkou", {"level_as_trump_in_no_trump": True, "no_trump_enabled": False},
     "RULE_CONFIG_INVALID"),
    ("gongzhu", {"decks": 3}, "RULE_DECKS_INVALID"),
    ("gongzhu", {"players": 5}, "RULE_PLAYERS_INVALID"),
    ("gongzhu", {"target_score": 400}, "RULE_PARAM_VALUE_INVALID"),
    ("gongzhu", {"round_limit": 5}, "RULE_PARAM_VALUE_INVALID"),
    ("gongzhu", {"team_mode": "solo2"}, "RULE_PARAM_VALUE_INVALID"),
    ("gongzhu", {"pair_vs_non_pair_mode": "diamondWeak"}, "RULE_PARAM_VALUE_INVALID"),
    ("gongzhu", {"reveal_rate_mode": "flat5"}, "RULE_PARAM_VALUE_INVALID"),
    ("gongzhu", {"team_mode": "pig_sheep", "allow_dim_reveal": True}, "RULE_CONFIG_INVALID"),
    ("guandan", {"decks": 1}, "RULE_DECKS_INVALID"),
    ("guandan", {"players": 3}, "RULE_PLAYERS_INVALID"),
    ("guandan", {"level_start": 15}, "RULE_PARAM_VALUE_INVALID"),
    ("guandan", {"pass_ace_requires": "both_down"}, "RULE_PARAM_VALUE_INVALID"),
    ("guandan", {"anti_tribute_mode": "total"}, "RULE_PARAM_VALUE_INVALID"),
    ("guandan", {"report_threshold": 8}, "RULE_PARAM_VALUE_INVALID"),
    ("guandan", {"return_max": 12}, "RULE_PARAM_VALUE_INVALID"),
    ("guandan", {"return_restriction": "under_10"}, "RULE_PARAM_VALUE_INVALID"),
    ("guandan", {"ace_must_play": False, "reset_after_three_ace_fail": True},
     "RULE_CONFIG_INVALID"),
]


@pytest.mark.parametrize("familyCode,config,expectedCode", PARAM_MATRIX)
def test_param_matrix_returns_field_level_error(store, client, familyCode, config, expectedCode):
    resp = client.post(
        "/api/rules/templates",
        json={"rule_family_code": familyCode, "template_name": "坏模板", "config": config},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["code"] == expectedCode, body
    assert body["detail"], body
    # 不落库：坏配置一条都不写
    assert not _audits(store, "TEMPLATE_CREATE")


def test_invalid_params_report_every_field(store, client):
    resp = client.post(
        "/api/rules/templates",
        json={
            "rule_family_code": "shuangkou",
            "template_name": "多错",
            "config": {"decks": 5, "players": 3, "level_start": 99},
        },
        headers=_headers(ALICE),
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert "副数" in detail and "人数" in detail and "起始级牌" in detail


def test_valid_config_merges_defaults(store, client):
    resp = client.post(
        "/api/rules/templates",
        json={
            "rule_family_code": "guandan",
            "template_name": "掼蛋·双下",
            "description": "过 A 需双下",
            "config": {"pass_ace_requires": "double_down"},
        },
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text
    template = resp.json()["template"]
    assert template["group_id"] == store.groupID("alpha")
    assert template["preset"] is False
    assert template["owner_login_id"] == ALICE
    assert template["rule_family_code"] == "guandan"
    assert template["config"]["pass_ace_requires"] == "double_down"
    # 少写的键按默认值补齐
    assert template["config"]["decks"] == 2
    assert template["config"]["report_threshold"] == 10
    assert template["config"]["turn_timeout"] == {"enabled": False, "seconds": 0}

    created = _audits(store, "TEMPLATE_CREATE")
    assert len(created) == 1
    assert created[0]["targetType"] == "RULE_TEMPLATE"
    assert created[0]["operatorLoginID"] == ALICE


def test_template_json_has_no_camel_case_turn_timeout(store, client):
    """模板 JSON 全部 snake_case：不出现 camelCase 的 `turnTimeout` 键。"""
    resp = client.post(
        "/api/rules/templates",
        json={
            "rule_family_code": "shuangkou",
            "template_name": "限时模板",
            "config": {"turn_timeout": {"enabled": True, "seconds": 30}},
        },
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text
    template = resp.json()["template"]
    assert "turnTimeout" not in template["config"]
    assert template["config"]["turn_timeout"] == {"enabled": True, "seconds": 30}

    stored = store.query_pk_rule_template_by_id(template["rec_id"])
    assert "turnTimeout" not in stored["configJson"]
    assert set(stored["configJson"]) == {
        spec["key"] for spec in registry.require("shuangkou").params
    }


# ================================================================ 出牌限时


@pytest.mark.parametrize(
    "value,ok",
    [
        ({"enabled": True, "seconds": 10}, True),
        ({"enabled": True, "seconds": 120}, True),
        ({"enabled": False, "seconds": 0}, True),
        ({"enabled": False, "seconds": 9}, True),
        ({"enabled": False, "seconds": 999}, True),
        ({"enabled": True, "seconds": 9}, False),
        ({"enabled": True, "seconds": 121}, False),
        ({"enabled": True, "seconds": 0}, False),
        ({"enabled": True}, False),
        ({"enabled": "true", "seconds": 30}, False),
        ({"enabled": True, "seconds": 30, "extra": 1}, False),
        ("30", False),
    ],
)
def test_validate_turn_timeout(value, ok):
    if ok:
        result = ruleService.validateTurnTimeout(value)
        assert result["enabled"] is bool(value.get("enabled", False))
    else:
        with pytest.raises(ruleService.RuleServiceError) as error:
            ruleService.validateTurnTimeout(value)
        assert error.value.code == "RULE_TURN_TIMEOUT_INVALID"


def test_turn_timeout_rejected_on_template_save(store, client):
    resp = client.post(
        "/api/rules/templates",
        json={
            "rule_family_code": "gongzhu",
            "template_name": "限时 9 秒",
            "config": {"turn_timeout": {"enabled": True, "seconds": 9}},
        },
        headers=_headers(ALICE),
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "RULE_TURN_TIMEOUT_INVALID"

    resp = client.post(
        "/api/rules/templates",
        json={
            "rule_family_code": "gongzhu",
            "template_name": "限时 121 秒",
            "config": {"turn_timeout": {"enabled": True, "seconds": 121}},
        },
        headers=_headers(ALICE),
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "RULE_TURN_TIMEOUT_INVALID"


# ================================================================ 预置只读


def test_preset_is_readonly_and_can_be_copied(store, client):
    presetID = store.presetID("shuangkou_standard")

    patched = client.patch(
        f"/api/rules/templates/{presetID}",
        json={"template_name": "改预置"},
        headers=_headers(ALICE),
    )
    assert patched.status_code == 403
    assert patched.json()["code"] == "TEMPLATE_PRESET_READONLY"

    deleted = client.delete(
        f"/api/rules/templates/{presetID}", headers=_headers(ALICE)
    )
    assert deleted.status_code == 403
    assert deleted.json()["code"] == "TEMPLATE_PRESET_READONLY"

    copied = client.post(
        f"/api/rules/templates/{presetID}/copy",
        json={"template_name": "我的升级"},
        headers=_headers(ALICE),
    )
    assert copied.status_code == 200, copied.text
    template = copied.json()["template"]
    assert template["preset"] is False
    assert template["group_id"] == store.groupID("alpha")
    assert template["owner_login_id"] == ALICE
    assert template["template_name"] == "我的升级"
    assert template["config"] == store.query_pk_rule_template_by_id(presetID)["configJson"]

    edited = client.patch(
        f"/api/rules/templates/{template['rec_id']}",
        json={"config": {"level_start": 5}},
        headers=_headers(ALICE),
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["template"]["config"]["level_start"] == 5
    assert len(_audits(store, "TEMPLATE_COPY")) == 1
    assert len(_audits(store, "TEMPLATE_UPDATE")) == 1


def test_member_cannot_edit_others_template(store, client):
    templateID = store.addTemplate(
        store.groupID("alpha"), "shuangkou", "Alice 的模板", {"decks": 2}, ALICE
    )
    resp = client.patch(
        f"/api/rules/templates/{templateID}",
        json={"template_name": "Carol 改"},
        headers=_headers(CAROL),
    )
    assert resp.status_code == 403
    assert resp.json()["code"] == "FORBIDDEN"

    # 管理员可以改
    resp = client.patch(
        f"/api/rules/templates/{templateID}",
        json={"template_name": "Bob 改"},
        headers=_headers(BOB),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["template"]["template_name"] == "Bob 改"


def test_template_family_code_cannot_change(store, client):
    templateID = store.addTemplate(
        store.groupID("alpha"), "shuangkou", "Alice 的模板", {"decks": 2}, ALICE
    )
    resp = client.patch(
        f"/api/rules/templates/{templateID}",
        json={"rule_family_code": "guandan"},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "TEMPLATE_FAMILY_MISMATCH"


def test_deactivate_hides_template_from_list(store, client):
    templateID = store.addTemplate(
        store.groupID("alpha"), "gongzhu", "拱猪备用", {"decks": 1}, ALICE
    )
    listed = client.get("/api/rules/templates", headers=_headers(ALICE)).json()["templates"]
    assert templateID in {item["rec_id"] for item in listed}

    resp = client.patch(
        f"/api/rules/templates/{templateID}",
        json={"active_flag": False},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["template"]["active"] is False

    listed = client.get("/api/rules/templates", headers=_headers(ALICE)).json()["templates"]
    assert templateID not in {item["rec_id"] for item in listed}


# ================================================================ 群隔离


def test_cross_group_template_is_invisible(store, client):
    betaID = store.addTemplate(store.groupID("beta"), "guandan", "邻居的掼蛋", {"decks": 2}, DAVE)

    listed = client.get("/api/rules/templates", headers=_headers(ALICE)).json()["templates"]
    assert betaID not in {item["rec_id"] for item in listed}
    assert {item["group_id"] for item in listed} <= {0, store.groupID("alpha")}

    detail = client.get(f"/api/rules/templates/{betaID}", headers=_headers(ALICE))
    assert detail.status_code == 403
    assert detail.json()["code"] == "NOT_GROUP_MEMBER"

    patched = client.patch(
        f"/api/rules/templates/{betaID}", json={"template_name": "越权"}, headers=_headers(ALICE)
    )
    assert patched.status_code == 403

    copied = client.post(f"/api/rules/templates/{betaID}/copy", json={}, headers=_headers(ALICE))
    assert copied.status_code == 403

    snapshot = client.post(
        f"/api/rules/templates/{betaID}/snapshot", headers=_headers(ALICE)
    )
    assert snapshot.status_code == 403

    # 群主本人可见
    own = client.get(f"/api/rules/templates/{betaID}", headers=_headers(DAVE))
    assert own.status_code == 200, own.text


# ================================================================ 快照


def test_snapshot_has_frozen_shape(store, client):
    presetID = store.presetID("guandan_standard")
    resp = client.post(
        f"/api/rules/templates/{presetID}/snapshot", headers=_headers(ALICE)
    )
    assert resp.status_code == 200, resp.text
    snapshot = resp.json()["rule_snapshot"]

    assert list(snapshot) == [
        "snapshotVersion",
        "ruleFamilyCode",
        "templateID",
        "templateName",
        "params",
        "frozenAt",
    ]
    assert snapshot["snapshotVersion"] == 1
    assert snapshot["ruleFamilyCode"] == "guandan"
    assert snapshot["templateID"] == presetID
    assert snapshot["templateName"] == "掼蛋·标准"
    assert len(snapshot["frozenAt"]) == 14 and snapshot["frozenAt"].isdigit()
    # params 是补齐后的完整对象，键集合等于族参数集合
    assert set(snapshot["params"]) == {
        spec["key"] for spec in registry.require("guandan").params
    }


def test_snapshot_override_turn_timeout_without_touching_template(store, client):
    presetID = store.presetID("shuangkou_standard")
    before = store.query_pk_rule_template_by_id(presetID)["configJson"]

    resp = client.post(
        f"/api/rules/templates/{presetID}/snapshot",
        json={"turn_timeout": {"enabled": True, "seconds": 45}},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["rule_snapshot"]["params"]["turn_timeout"] == {
        "enabled": True,
        "seconds": 45,
    }
    # 07 §0.5：只写本场快照，不改模板
    assert store.query_pk_rule_template_by_id(presetID)["configJson"] == before

    bad = client.post(
        f"/api/rules/templates/{presetID}/snapshot",
        json={"turn_timeout": {"enabled": True, "seconds": 5}},
        headers=_headers(ALICE),
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "RULE_TURN_TIMEOUT_INVALID"


def test_snapshot_override_decks_without_touching_template(store, client):
    presetID = store.presetID("shuangkou_standard")
    before = store.query_pk_rule_template_by_id(presetID)["configJson"]

    resp = client.post(
        f"/api/rules/templates/{presetID}/snapshot",
        json={"decks": 3},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["rule_snapshot"]["params"]["decks"] == 3
    assert store.query_pk_rule_template_by_id(presetID)["configJson"] == before

    bad = client.post(
        f"/api/rules/templates/{presetID}/snapshot",
        json={"decks": 5},
        headers=_headers(ALICE),
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "RULE_DECKS_INVALID"


def test_snapshot_is_frozen_after_template_change(store, client):
    """改模板不影响已生成的快照：旧快照逐字节不变，新快照跟随模板。"""
    templateID = store.addTemplate(
        store.groupID("alpha"), "shuangkou", "可改模板", {"decks": 2, "level_start": 2}, ALICE
    )
    first = ruleService.buildSnapshot("shuangkou", templateID, frozenAt=FROZEN_AT)
    firstText = _snapshotText(first)

    resp = client.patch(
        f"/api/rules/templates/{templateID}",
        json={"config": {"decks": 2, "level_start": 7}},
        headers=_headers(ALICE),
    )
    assert resp.status_code == 200, resp.text

    assert _snapshotText(first) == firstText
    assert first["params"]["level_start"] == 2

    second = ruleService.buildSnapshot("shuangkou", templateID, frozenAt=FROZEN_AT)
    assert second["params"]["level_start"] == 7
    assert _snapshotText(second) != firstText
    # 快照之间互不共享可变对象
    assert first["params"] is not second["params"]
    assert first["params"]["turn_timeout"] is not second["params"]["turn_timeout"]


def test_snapshot_rejects_unknown_override(store):
    presetID = store.presetID("gongzhu_2deck_1000")
    with pytest.raises(ruleService.RuleServiceError) as error:
        ruleService.buildSnapshot("gongzhu", presetID, {"level_start": 5})
    assert error.value.code == "RULE_PARAM_UNKNOWN"


def test_snapshot_rejects_family_mismatch(store):
    presetID = store.presetID("gongzhu_2deck_1000")
    with pytest.raises(ruleService.RuleServiceError) as error:
        ruleService.buildSnapshot("shuangkou", presetID)
    assert error.value.code == "TEMPLATE_FAMILY_MISMATCH"


def test_snapshot_of_unknown_template(store):
    with pytest.raises(ruleService.RuleServiceError) as error:
        ruleService.buildSnapshot("shuangkou", 9999)
    assert error.value.code == "TEMPLATE_NOT_FOUND"


def test_deleted_template_disappears(store, client):
    templateID = store.addTemplate(
        store.groupID("alpha"), "gongzhu", "待删模板", {"decks": 1}, ALICE
    )
    resp = client.delete(f"/api/rules/templates/{templateID}", headers=_headers(ALICE))
    assert resp.status_code == 200, resp.text
    assert resp.json()["ok"] is True
    assert store.query_pk_rule_template_by_id(templateID) == {}
    assert len(_audits(store, "TEMPLATE_DELETE")) == 1

    # 软删后快照仍可溯源（只作 templateID 记录，不 join 渲染）
    detail = client.get(f"/api/rules/templates/{templateID}", headers=_headers(ALICE))
    assert detail.status_code == 404
