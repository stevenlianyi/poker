"""种子数据：3 个玩法族 + 3 套预置模板 + 内置皮肤 `cc0-classic` 与其 56 条牌面资源（02 §7）。

口径（03 §2、§4；05 §5.1）：
  - 玩法族的 `capabilityJson` 与预置模板的 `configJson` 在此**硬编码**，
    逐字来自 03，避免「代码与库不同步」；S5 之后若引擎注册表成为唯一来源，再改指向注册表；
  - 预置模板 `groupID=0`、`presetFlag='1'`、`ownerLoginID=NULL`、`activeFlag='1'`，只读；
  - 已存在的族行会被覆盖成这里的 capability（代码资产），其余运营列不动；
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

# ---------- 玩法族（03 §2.4–§2.6） ----------

SHUANGKOU_CAPABILITY = {
    "decks": {"allowed": [1, 2, 3, 4], "default": 2, "jokers": "2N"},
    "players": {"allowed": [4], "default": 4},
    "patterns": [
        {"id": "single", "name": "单张"},
        {"id": "pair", "name": "对子", "requires": {"decks": [2, 3, 4]}},
        {"id": "tractor", "name": "拖拉机", "requires": {"decks": [2, 3, 4]}},
        {"id": "throw", "name": "甩牌"},
    ],
    "actions": ["reveal_trump", "counter_trump", "bury_bottom", "play"],
    "params": [
        {"key": "decks", "type": "int", "default": 2, "allowed": [1, 2, 3, 4], "label": "副数"},
        {"key": "players", "type": "int", "default": 4, "allowed": [4], "label": "人数"},
        {"key": "level_start", "type": "int", "default": 2, "min": 2, "max": 14, "label": "起始级牌"},
        {"key": "allow_counter", "type": "bool", "default": True, "label": "允许反主"},
        {"key": "no_trump_enabled", "type": "bool", "default": True, "label": "允许亮王无主"},
        {
            "key": "level_as_trump_in_no_trump",
            "type": "bool",
            "default": False,
            "label": "无主局级牌作主",
        },
        {"key": "sweep_strict", "type": "bool", "default": True, "label": "甩牌被管住强制改小"},
        {
            "key": "max_consecutive_dealer",
            "type": "int",
            "default": 0,
            "min": 0,
            "max": 5,
            "label": "连庄上限 0为不限",
        },
        {"key": "ace_must_win", "type": "bool", "default": True, "label": "打A须在A上赢一局"},
        {
            "key": "turn_timeout",
            "type": "object",
            "default": {"enabled": False, "seconds": 0},
            "label": "出牌限时",
        },
    ],
    "switches": [
        "allow_counter",
        "no_trump_enabled",
        "level_as_trump_in_no_trump",
        "sweep_strict",
        "ace_must_win",
    ],
    "scoring": {
        "model": "points_then_level",
        "score_unit": "level",
        "promotion_step": 40,
        "bottom_multiplier": "cardCount",
        "bottom_trigger": "defenders_win_last_trick",
        "score_cards": {"5": 5, "10": 10, "K": 10},
    },
}

GONGZHU_CAPABILITY = {
    "decks": {"allowed": [1, 2], "default": 2, "jokers": "0"},
    "players": {"allowed": [4], "default": 4},
    "patterns": [
        {"id": "single", "name": "单张"},
        {"id": "pair", "name": "对子", "requires": {"decks": [2]}},
    ],
    "actions": ["reveal", "play"],
    "params": [
        {"key": "decks", "type": "int", "default": 2, "allowed": [1, 2], "label": "副数"},
        {"key": "players", "type": "int", "default": 4, "allowed": [4], "label": "人数"},
        {"key": "allow_dim_reveal", "type": "bool", "default": True, "label": "允许暗亮"},
        {
            "key": "target_score",
            "type": "int",
            "default": 1000,
            "allowed": [300, 500, 1000, 0],
            "label": "全场目标分 0为无上限",
        },
        {
            "key": "round_limit",
            "type": "int",
            "default": 0,
            "allowed": [0, 4, 8, 16],
            "label": "局数上限 0为不限",
        },
        {
            "key": "team_mode",
            "type": "string",
            "default": "solo",
            "allowed": ["solo", "partner", "pig_sheep"],
            "label": "阵营模式",
        },
        {
            "key": "reveal_rate_mode",
            "type": "string",
            "default": "standard",
            "allowed": ["standard", "flat4", "square"],
            "label": "亮牌倍率口径",
        },
        {
            "key": "pair_vs_non_pair_mode",
            "type": "string",
            "default": "diamondStrong",
            "allowed": ["diamondStrong"],
            "label": "对子与非对比较口径",
        },
        {"key": "color_restricted_discard", "type": "bool", "default": False, "label": "垫牌红黑限制"},
        {
            "key": "turn_timeout",
            "type": "object",
            "default": {"enabled": False, "seconds": 0},
            "label": "出牌限时",
        },
    ],
    "switches": ["allow_dim_reveal", "color_restricted_discard"],
    "scoring": {
        "model": "penalty_accumulate",
        "score_unit": "point",
        "zero_sum": False,
        "reveal_weight": {"none": 1, "dim": 2, "bright": 4},
        "slam_flip": True,
        "all_red_flip": True,
        "transformer_blank_squeeze_base": 25,
    },
}

GUANDAN_CAPABILITY = {
    "decks": {"allowed": [2], "default": 2, "jokers": "2N"},
    "players": {"allowed": [4], "default": 4},
    "patterns": [
        {"id": "single", "name": "单张"},
        {"id": "pair", "name": "对子"},
        {"id": "triple", "name": "三同张"},
        {"id": "triple_with_one", "name": "三带一"},
        {"id": "triple_with_pair", "name": "三带二"},
        {"id": "four_with_two", "name": "四带二"},
        {"id": "straight", "name": "顺子"},
        {"id": "straight_flush", "name": "同花顺"},
        {"id": "consecutive_pairs", "name": "连对"},
        {"id": "steel_plate", "name": "钢板"},
        {"id": "bomb", "name": "炸弹"},
        {"id": "joker_bomb", "name": "天王炸"},
    ],
    "actions": ["tribute", "return_tribute", "play", "pass"],
    "params": [
        {"key": "decks", "type": "int", "default": 2, "allowed": [2], "label": "副数"},
        {"key": "players", "type": "int", "default": 4, "allowed": [4], "label": "人数"},
        {"key": "level_start", "type": "int", "default": 2, "min": 2, "max": 14, "label": "起始级牌"},
        {"key": "ace_must_play", "type": "bool", "default": True, "label": "A必打"},
        {
            "key": "pass_ace_requires",
            "type": "string",
            "default": "not_last",
            "allowed": ["not_last", "double_down"],
            "label": "过A门槛",
        },
        {
            "key": "reset_after_three_ace_fail",
            "type": "bool",
            "default": True,
            "label": "三次打A不过退回2",
        },
        {"key": "streak_bonus", "type": "bool", "default": False, "label": "连游奖励"},
        {
            "key": "anti_tribute_mode",
            "type": "string",
            "default": "two_big_jokers_total",
            "allowed": ["two_big_jokers_total", "same_player_two_big_jokers"],
            "label": "抗贡判定",
        },
        {
            "key": "report_threshold",
            "type": "int",
            "default": 10,
            "allowed": [6, 10],
            "label": "报牌阈值",
        },
        {"key": "return_max", "type": "int", "default": 10, "allowed": [10], "label": "还贡点数上限"},
        {
            "key": "return_restriction",
            "type": "string",
            "default": "any_under_10",
            "allowed": ["any_under_10", "no_level_card"],
            "label": "还贡限制",
        },
        {
            "key": "turn_timeout",
            "type": "object",
            "default": {"enabled": False, "seconds": 0},
            "label": "出牌限时",
        },
    ],
    "switches": ["ace_must_play", "reset_after_three_ace_fail", "streak_bonus"],
    "scoring": {
        "model": "rank_then_level",
        "score_unit": "level",
        "straight_min_length": 5,
        "bomb_levels": [
            "bomb4",
            "bomb5",
            "straight_flush",
            "bomb6",
            "bomb7",
            "bomb8",
            "joker_bomb",
        ],
    },
}

# (code, 名称, engineCode, deckSetCode, capability, sortOrder, memo)
RULE_FAMILY_ROWS = [
    (
        "shuangkou",
        "升级(双扣)",
        "shuangkou",
        "2",
        SHUANGKOU_CAPABILITY,
        10,
        "别名：双抠 / 拖拉机 / 80 分；规则见 07 §1",
    ),
    ("gongzhu", "拱猪", "gongzhu", "2", GONGZHU_CAPABILITY, 20, "一副/两副；规则见 07 §2"),
    ("guandan", "掼蛋", "guandan", "2", GUANDAN_CAPABILITY, 30, "2 副 108 张固定；规则见 07 §3"),
]

# ---------- 预置模板（03 §4.1–§4.3） ----------

RULE_TEMPLATE_ROWS = [
    {
        "templateCode": "shuangkou_standard",
        "ruleFamilyCode": "shuangkou",
        "templateName": "升级(双扣)·标准 2 副",
        "description": "2 副 108 张，底牌 8 张，抠底按张数，先过 A 者胜。规则见 07 第 1 章。",
        "configJson": {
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
        "sortOrder": 10,
    },
    {
        "templateCode": "gongzhu_2deck_1000",
        "ruleFamilyCode": "gongzhu",
        "templateName": "拱猪·两副 1000 分",
        "description": "2 副 104 张去王，各自为战，任一家累计分达正负 1000 分结束。规则见 07 第 2 章。",
        "configJson": {
            "decks": 2,
            "players": 4,
            "allow_dim_reveal": True,
            "target_score": 1000,
            "round_limit": 0,
            "team_mode": "solo",
            "reveal_rate_mode": "standard",
            "pair_vs_non_pair_mode": "diamondStrong",
            "color_restricted_discard": False,
            "turn_timeout": {"enabled": False, "seconds": 0},
        },
        "sortOrder": 20,
    },
    {
        "templateCode": "guandan_standard",
        "ruleFamilyCode": "guandan",
        "templateName": "掼蛋·标准",
        "description": "2 副 108 张，逢人配，单下/双下进贡，过 A 即胜。规则见 07 第 3 章。",
        "configJson": {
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
        "sortOrder": 30,
    },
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
