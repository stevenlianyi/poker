"""数据层基线：JSON 归一化与事务回滚（S2 验收）。

无库环境（`MYSQL_SKIP_CONNECT=1` 或实例不可达）自动 skip；
有库时用事务 + 回滚验证，不留下任何测试数据。
"""

import uuid

import pytest

from common import mysqlCommon as comMysql
from common import miscCommon as misc
from config import mysqlSettings

DB_READY = mysqlSettings.dbW is not None and mysqlSettings.pingServer()

pytestmark = pytest.mark.skipif(
    not DB_READY,
    reason="无数据库连接（MYSQL_SKIP_CONNECT=1 或实例不可用）",
)


def test_json_column_list_is_frozen():
    assert comMysql.MYSQL_JSON_COLUMN_NAME_LIST == [
        "capabilityJson",
        "configJson",
        "ruleSnapshot",
        "teamStateJson",
        "scoreDeltaJson",
        "detailJson",
        "eventsJson",
    ]


def test_normalize_json_value():
    assert comMysql.normalizeJsonValue4DB(None) is None
    assert comMysql.normalizeJsonValue4DB("") is None
    assert comMysql.normalizeJsonValue4DB("   ") is None
    assert comMysql.normalizeJsonValue4DB({"a": 1}) == '{"a":1}'
    assert comMysql.normalizeJsonValue4DB([1, 2]) == "[1,2]"
    assert comMysql.normalizeJsonValue4DB({"名字": "拱猪"}) == '{"名字":"拱猪"}'
    assert comMysql.normalizeJsonValue4DB("[]") == "[]"


def test_json_loads_is_tolerant():
    assert misc.jsonLoads("", {}) == {}
    assert misc.jsonLoads("{bad json", {}) == {}
    assert misc.jsonLoads('{"a":1}', {}) == {"a": 1}


def test_empty_json_string_writes_null_without_error_3140():
    """`ruleSnapshot=''` 必须落成 NULL，而不是被 MySQL 当非法 JSON 拒绝。"""
    roomCode = str(uuid.uuid4().int)[:6].replace("0", "9")
    with pytest.raises(RuntimeError):
        with comMysql.transaction():
            recID = comMysql.insert_pk_room(
                comMysql.PK_ROOM_TABLE,
                {
                    "roomCode": roomCode,
                    "groupID": 0,
                    "roomName": "JSON 归一化用例",
                    "hostLoginID": "test_user",
                    "ruleFamilyCode": "shuangkou",
                    "ruleSnapshot": "",
                    "createdYMDHMS": misc.getTime(),
                },
            )
            assert recID > 0
            cnt = comMysql.mysqlDB.executeRead(
                "SELECT COUNT(*) AS num FROM pk_room WHERE roomCode = %s AND ruleSnapshot IS NULL",
                (roomCode,),
            )
            assert cnt > 0
            assert int(comMysql.mysqlDB.fetchOne()["num"]) == 1
            raise RuntimeError("rollback")


def test_transaction_rollback_discards_insert():
    versionCode = "t_" + uuid.uuid4().hex[:8]
    with pytest.raises(RuntimeError):
        with comMysql.transaction():
            assert (
                comMysql.insert_pk_schema_version(
                    comMysql.PK_SCHEMA_VERSION_TABLE,
                    {
                        "versionCode": versionCode,
                        "description": "回滚用例",
                        "appliedYMDHMS": misc.getTime(),
                    },
                )
                > 0
            )
            raise RuntimeError("rollback")

    rows = comMysql.queryTableGeneral(
        comMysql.PK_SCHEMA_VERSION_TABLE,
        condList=[["versionCode", "=", versionCode]],
        delFlag="",
        limitNum=1,
    )
    assert rows == []
