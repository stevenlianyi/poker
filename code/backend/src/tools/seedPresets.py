"""种子数据：3 个玩法族 + 3 套预置模板 + 内置皮肤 `cc0-classic` 与其 56 条牌面资源（02 §7）。

口径（03 §2、§4；05 §5.1）：
  - S5 起 `game/families/registry.py` 是族能力与预置模板的**唯一来源**：本文件从注册表
    取 `capabilityJson` 与预置 `configJson`，代码与库不会各存一份真值；
  - 预置模板 `groupID=0`、`presetFlag='1'`、`ownerLoginID=NULL`、`activeFlag='1'`，只读；
  - 已存在的族行会被覆盖成注册表里的 capability（代码资产），其余运营列不动；
  - `pk_skin_asset` 的 56 个 `card_key` 与 05 §5.1 一字不差。

幂等口径：按唯一键（ruleFamilyCode / templateCode / skinCode / skinCardKey）先查后插，
重复执行不新增、不报错。

运行（工作目录 = code/backend/src）：
    python tools/seedPresets.py --env local          # 只灌种子
    python tools/initTables.py --env local --seed    # 建表 + 索引 + 种子
"""

import argparse
import os
import sys

parentdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parentdir)

from common import miscCommon as misc  # noqa: E402
from config import mysqlSettings as mysqlSettings  # noqa: E402

# ---------- 玩法族与预置模板（03 §2.4–§2.6、§4） ----------
# S5 起 registry 是唯一来源：capability 与预置模板都在 game/families/{code}/ 里声明，
# 本文件只做「按唯一键幂等灌库」，不再硬编码，避免代码与库两份真值（03 §2.2 第 6 项）。
from game.families import registry as ruleFamilies  # noqa: E402

# (code, 名称, engineCode, deckSetCode, capability, sortOrder, memo)
RULE_FAMILY_ROWS = [
    (
        plugin.family_code,
        plugin.display_name,
        plugin.engine_code,
        plugin.deck_set_code,
        plugin.capability,
        plugin.sort_order,
        plugin.memo,
    )
    for plugin in ruleFamilies.listFamilies()
]

RULE_TEMPLATE_ROWS = [
    {
        "templateCode": preset.template_code,
        "ruleFamilyCode": plugin.family_code,
        "templateName": preset.template_name,
        "description": preset.description,
        "configJson": preset.config,
        "sortOrder": preset.sort_order,
    }
    for plugin in ruleFamilies.listFamilies()
    for preset in plugin.presets
]

# ---------- 内置皮肤与 56 个 card_key（05 §5.1） ----------

BUILTIN_SKIN = {
    "skinCode": "cc0-classic",
    "skinName": "CC0 经典",
    "groupID": 0,
    "previewFileID": "cards/cc0-classic/BACK_BLUE.svg",
    "cardAspect": 0.7143,
    "defaultFlag": "1",
    "skinStatus": "ENABLED",
    "sortOrder": 10,
}

_CARD_SUIT_LIST = ["S", "H", "C", "D"]
_CARD_RANK_LIST = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]


def cardKeyList() -> list[str]:
    """56 个 card_key：四花色各 13 + 2 张王 + 2 张牌背（顺序与 05 §5.1 一致）。"""
    keys = [f"{suit}{rank}" for suit in _CARD_SUIT_LIST for rank in _CARD_RANK_LIST]
    keys.extend(["JOKER_SMALL", "JOKER_BIG", "BACK_BLUE", "BACK_RED"])
    return keys


ASSET_WIDTH = 1500
ASSET_HEIGHT = 2100


# ---------- 写入 ----------


def _queryOne(tableName, keyName, keyValue):
    from common import mysqlCommon as comMysql

    rows = comMysql.queryTableGeneral(
        tableName,
        condList=[[keyName, "=", keyValue]],
        delFlag="",
        order="create",
        limitNum=1,
    )
    return rows[0] if rows else None


def seedRuleFamilies() -> tuple[int, int]:
    """玩法族行；已存在的族同步 capability 等代码资产。返回 (新增, 同步)。"""
    from common import mysqlCommon as comMysql

    created = 0
    refreshed = 0
    for code, name, engineCode, deckSetCode, capability, sortOrder, memo in RULE_FAMILY_ROWS:
        row = _queryOne(comMysql.PK_RULE_FAMILY_TABLE, "ruleFamilyCode", code)
        if row:
            current = row.get("capabilityJson") or {}
            if current != capability or str(row.get("engineCode") or "") != engineCode:
                comMysql.update_pk_rule_family(
                    comMysql.PK_RULE_FAMILY_TABLE,
                    int(row.get("recID") or 0),
                    {
                        "ruleFamilyName": name,
                        "engineCode": engineCode,
                        "deckSetCode": deckSetCode,
                        "capabilityJson": capability,
                        "sortOrder": sortOrder,
                        "memo": memo,
                        "modifyID": "seedPresets",
                        "modifyYMDHMS": misc.getTime(),
                    },
                )
                refreshed += 1
            continue
        dataSet = {
            "ruleFamilyCode": code,
            "ruleFamilyName": name,
            "engineCode": engineCode,
            "deckSetCode": deckSetCode,
            "capabilityJson": capability,
            "ruleFamilyStatus": "ENABLED",
            "sortOrder": sortOrder,
            "memo": memo,
            "regID": "seedPresets",
            "regYMDHMS": misc.getTime(),
        }
        if comMysql.insert_pk_rule_family(comMysql.PK_RULE_FAMILY_TABLE, dataSet) > 0:
            created += 1
    return created, refreshed


def seedRuleTemplates() -> tuple[int, int]:
    """预置模板；groupID=0 / presetFlag='1' / ownerLoginID=NULL，按 templateCode 幂等。"""
    from common import mysqlCommon as comMysql

    created = 0
    refreshed = 0
    for preset in RULE_TEMPLATE_ROWS:
        row = _queryOne(comMysql.PK_RULE_TEMPLATE_TABLE, "templateCode", preset["templateCode"])
        if row:
            isPreset = str(row.get("presetFlag") or "") == "1" and int(row.get("groupID") or 0) == 0
            if isPreset and (row.get("configJson") or {}) != preset["configJson"]:
                comMysql.update_pk_rule_template(
                    comMysql.PK_RULE_TEMPLATE_TABLE,
                    int(row.get("recID") or 0),
                    {
                        "templateName": preset["templateName"],
                        "description": preset["description"],
                        "configJson": preset["configJson"],
                        "modifyID": "seedPresets",
                        "modifyYMDHMS": misc.getTime(),
                    },
                )
                refreshed += 1
            continue
        dataSet = {
            "templateCode": preset["templateCode"],
            "groupID": 0,
            "ruleFamilyCode": preset["ruleFamilyCode"],
            "templateName": preset["templateName"],
            "description": preset["description"],
            "configJson": preset["configJson"],
            "presetFlag": "1",
            "ownerLoginID": None,
            "activeFlag": "1",
            "sortOrder": preset["sortOrder"],
            "regID": "seedPresets",
            "regYMDHMS": misc.getTime(),
        }
        if comMysql.insert_pk_rule_template(comMysql.PK_RULE_TEMPLATE_TABLE, dataSet) > 0:
            created += 1
    return created, refreshed


def seedSkin() -> tuple[int, int]:
    """内置皮肤 `cc0-classic`；按 skinCode 幂等，已存在只纠正状态与默认标记。

    返回 (新增条数, skinID)：已存在时新增为 0，skinID 照常返回供资源行使用。
    """
    from common import mysqlCommon as comMysql

    row = _queryOne(comMysql.PK_SKIN_TABLE, "skinCode", BUILTIN_SKIN["skinCode"])
    if row:
        fixSet = {}
        if str(row.get("skinStatus") or "") != BUILTIN_SKIN["skinStatus"]:
            fixSet["skinStatus"] = BUILTIN_SKIN["skinStatus"]
        if str(row.get("defaultFlag") or "") != BUILTIN_SKIN["defaultFlag"]:
            fixSet["defaultFlag"] = BUILTIN_SKIN["defaultFlag"]
        if fixSet:
            fixSet["modifyID"] = "seedPresets"
            fixSet["modifyYMDHMS"] = misc.getTime()
            comMysql.update_pk_skin(comMysql.PK_SKIN_TABLE, int(row.get("recID") or 0), fixSet)
        return 0, int(row.get("recID") or 0)

    dataSet = dict(BUILTIN_SKIN)
    dataSet["regID"] = "seedPresets"
    dataSet["regYMDHMS"] = misc.getTime()
    skinID = int(comMysql.insert_pk_skin(comMysql.PK_SKIN_TABLE, dataSet) or 0)
    return (1 if skinID > 0 else 0), skinID


def seedSkinAssets(skinID: int) -> int:
    """56 条牌面资源；按 skinCardKey 幂等。缺图不写行的口径（02 §3.14）按资源实况补齐。"""
    from common import mysqlCommon as comMysql

    if skinID <= 0:
        return 0
    created = 0
    skinCode = BUILTIN_SKIN["skinCode"]
    for sortOrder, cardKey in enumerate(cardKeyList(), start=1):
        skinCardKey = f"{skinCode}_{cardKey}"
        if _queryOne(comMysql.PK_SKIN_ASSET_TABLE, "skinCardKey", skinCardKey):
            continue
        dataSet = {
            "skinCardKey": skinCardKey,
            "skinID": skinID,
            "groupID": 0,
            "cardKey": cardKey,
            "fileID": f"cards/{skinCode}/{cardKey}.svg",
            "thumbFileID": None,
            "width": ASSET_WIDTH,
            "height": ASSET_HEIGHT,
            "fileSize": 0,
            "sortOrder": sortOrder,
            "regID": "seedPresets",
            "regYMDHMS": misc.getTime(),
        }
        if comMysql.insert_pk_skin_asset(comMysql.PK_SKIN_ASSET_TABLE, dataSet) > 0:
            created += 1
    return created


def installPresets() -> dict:
    """一次性灌全部种子，返回各类新增条数（幂等，可重复调用）。"""
    if mysqlSettings.dbW is None:
        raise RuntimeError("未建立数据库连接(MYSQL_SKIP_CONNECT=1)，无法灌种子")

    familyCreated, familyRefreshed = seedRuleFamilies()
    templateCreated, templateRefreshed = seedRuleTemplates()
    skinCreated, skinID = seedSkin()
    assetCreated = seedSkinAssets(skinID)

    if familyRefreshed:
        print(f"[seedPresets] 已同步 {familyRefreshed} 个族的 capabilityJson")
    if templateRefreshed:
        print(f"[seedPresets] 已同步 {templateRefreshed} 个预置模板的 configJson")

    return {
        "ruleFamily": familyCreated,
        "ruleTemplate": templateCreated,
        "skin": skinCreated,
        "skinAsset": assetCreated,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="灌入玩法族 / 预置模板 / 内置皮肤与牌面资源")
    parser.add_argument("--env", default="local", choices=["local", "test_server", "server_01"])
    parser.add_argument("--test", action="store_true", help="指向测试库 poker_test")
    args = parser.parse_args(argv)

    os.environ["POKER_APP_ENV"] = args.env
    if args.test or args.env == "test_server":
        os.environ["POKER_DB_NAME"] = "poker_test"
        os.environ["POKER_DB_READ_NAME"] = "poker_test"

    counts = installPresets()
    print(
        "[seedPresets] env:%s db:%s -> %s"
        % (
            os.environ.get("POKER_APP_ENV"),
            mysqlSettings.DB_WRITE_NAME,
            counts,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
