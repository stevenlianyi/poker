"""皮肤域服务：内置牌组托管、清单与资源映射（05 §5、04 §8 #38–#39）。

一期口径（05 §5.5，S13）：
  - 只有内置 `cc0-classic`；不开放上传、不做皮肤物理删除；
  - 资源 URL 固定为 `{PUBLIC_URL}/cards/{skin_code}/{card_key}.svg`，
    路径只由代码常量拼出，**不接受用户输入路径**；
  - 56 个 `card_key` 是代码常量（05 §5.1），清单恒给全 56 条；
    单张缺图由前端 `onerror` 回退 CSS 牌面，整皮肤不可用回退 `cc0-classic`（05 §5.2）；
  - 清单/详情带 ETag（内容哈希前 8 位），`If-None-Match` 命中返回 304（04 §8）；
    `fallback` 恒为 `cc0-classic`。

分层（01 §2）：本模块只做数据装配与 ETag；群主/管理员权限在路由层。
"""

from __future__ import annotations

import hashlib
import json
import re

from common import mysqlCommon
from common.bizCommon import BizError
from config.localSettings import settings

__all__ = [
    "BUILTIN_SKIN_CODE",
    "CARD_ASPECT",
    "CARD_KEYS",
    "FALLBACK_SKIN_CODE",
    "SkinServiceError",
    "assetUrl",
    "cardKeyList",
    "etagMatches",
    "etagOf",
    "getSkin",
    "listSkins",
    "manifest",
]

# 内置皮肤与兜底（05 §5.5）：替换牌组时换 skin_code，不改这里的固定路径规则
BUILTIN_SKIN_CODE = "cc0-classic"
FALLBACK_SKIN_CODE = BUILTIN_SKIN_CODE
BUILTIN_SKIN_NAME = "CC0 经典"

# 05 §5.2 / §5.1：容器比例 5:7；DB 列 cardAspect 保留 4 位
CARD_ASPECT = 0.7143

CARD_SUIT_LIST = ("S", "H", "C", "D")
CARD_RANK_LIST = ("2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A")

# 只允许 05 §5.1 的键与合法皮肤编码；任何用户输入都不能拼进文件路径
_CARD_KEY_PATTERN = re.compile(
    r"^(?:[SHDC](?:[2-9]|10|[JQKA])|JOKER_(?:SMALL|BIG)|BACK_(?:BLUE|RED))$"
)
_SKIN_CODE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


class SkinServiceError(BizError):
    """皮肤域业务异常（HTTP 状态 + 错误码 + 中文提示）。"""


def cardKeyList() -> list[str]:
    """56 个 card_key：四花色各 13 + 2 张王 + 2 张牌背（顺序与 05 §5.1 一致）。"""
    keys = [f"{suit}{rank}" for suit in CARD_SUIT_LIST for rank in CARD_RANK_LIST]
    keys.extend(["JOKER_SMALL", "JOKER_BIG", "BACK_BLUE", "BACK_RED"])
    return keys


CARD_KEYS: tuple[str, ...] = tuple(cardKeyList())


# ---------------------------------------------------------------- 资源路径


def assetUrl(cardKey: str, skinCode: str = BUILTIN_SKIN_CODE) -> str:
    """`{PUBLIC_URL}/cards/{skin}/{key}.svg`；键或皮肤编码非法时返回空串（不拼路径）。"""
    key = str(cardKey or "").strip().upper()
    skin = str(skinCode or BUILTIN_SKIN_CODE).strip().lower()
    if not _CARD_KEY_PATTERN.match(key) or not _SKIN_CODE_PATTERN.match(skin):
        return ""
    return f"{settings.public_url}/cards/{skin}/{key}.svg"


def _assetMap(skinCode: str, assetRows: list[dict]) -> dict[str, str]:
    """56 个键的 URL；DB 里带 fileID 的行覆盖默认路径（自定义皮肤用，本期不会出现）。"""
    mapping = {key: assetUrl(key, skinCode) for key in CARD_KEYS}
    for row in assetRows or []:
        key = str((row or {}).get("cardKey") or "").strip().upper()
        fileID = str((row or {}).get("fileID") or "").strip().lstrip("/")
        if key in mapping and fileID:
            mapping[key] = f"{settings.public_url}/{fileID}"
    return {key: mapping[key] for key in CARD_KEYS if mapping.get(key)}


# ---------------------------------------------------------------- 行映射


def _text(row: dict, key: str) -> str:
    value = (row or {}).get(key)
    return "" if value is None else str(value).strip()


def _flag(value) -> bool:
    return str(value or "").strip() in ("1", "true", "True")


def _aspect(value) -> float:
    """DECIMAL 列可能回 Decimal/str；非法值回退 5:7。"""
    try:
        aspect = float(value)
    except (TypeError, ValueError):
        return CARD_ASPECT
    return aspect if 0.5 <= aspect <= 1.0 else CARD_ASPECT


def _builtinRow() -> dict:
    """库里的内置行缺失时（未跑种子）用代码常量兜底，保证页面不空。"""
    return {
        "recID": 0,
        "skinCode": BUILTIN_SKIN_CODE,
        "skinName": BUILTIN_SKIN_NAME,
        "groupID": 0,
        "previewFileID": f"cards/{BUILTIN_SKIN_CODE}/BACK_BLUE.svg",
        "cardAspect": CARD_ASPECT,
        "defaultFlag": "1",
        "skinStatus": "ENABLED",
        "sortOrder": 10,
    }


def _publicSkin(row: dict, assetRows: list[dict]) -> dict:
    """02 §3.13 / §3.14 的 DB 行 -> 04 §8 的 skin 形状（snake_case）。"""
    skinCode = _text(row, "skinCode").lower()
    assets = _assetMap(skinCode, assetRows)

    preview = _text(row, "previewFileID").lstrip("/")
    if preview:
        previewUrl = f"{settings.public_url}/{preview}"
    else:
        previewUrl = assets.get("BACK_BLUE") or assets.get("BACK_RED") or ""

    return {
        "skin_code": skinCode,
        "skin_name": _text(row, "skinName") or skinCode,
        "group_id": mysqlCommon.toIntSafe(row.get("groupID")),
        "builtin": skinCode == BUILTIN_SKIN_CODE,
        "card_aspect": _aspect(row.get("cardAspect")),
        "is_default": _flag(row.get("defaultFlag")),
        "asset_count": len(assets),
        "preview_url": previewUrl,
        "assets": assets,
    }


def _assetsFor(skinID: int) -> list[dict]:
    if skinID <= 0:
        return []
    return mysqlCommon.query_pk_skin_asset_list(skinID)


# ---------------------------------------------------------------- 对外


def listSkins(groupID: int) -> dict:
    """本群可见皮肤：内置 + 本群自定义（本期只有内置），附 `fallback`（04 §8 #38）。"""
    rows = [
        row
        for row in mysqlCommon.query_pk_skin_list(groupID)
        if _text(row, "skinCode")
    ]

    if not any(_text(row, "skinCode").lower() == BUILTIN_SKIN_CODE for row in rows):
        rows.insert(0, _builtinRow())

    skins = []
    for row in rows:
        skins.append(_publicSkin(row, _assetsFor(mysqlCommon.toIntSafe(row.get("recID")))))

    return {"skins": skins, "fallback": FALLBACK_SKIN_CODE}


def getSkin(loginID: str, skinCode: str) -> dict:
    """单皮肤详情：内置恒可见；群自定义要求本群成员，否则一律 `SKIN_NOT_FOUND`。"""
    code = str(skinCode or "").strip().lower()
    if not _SKIN_CODE_PATTERN.match(code):
        raise SkinServiceError("SKIN_NOT_FOUND", "皮肤不存在")

    if code == BUILTIN_SKIN_CODE:
        row = mysqlCommon.query_pk_skin_by_code(code) or _builtinRow()
    else:
        row = mysqlCommon.query_pk_skin_by_code(code)
        if not row or _text(row, "skinStatus").upper() != "ENABLED":
            raise SkinServiceError("SKIN_NOT_FOUND", "皮肤不存在")
        groupID = mysqlCommon.toIntSafe(row.get("groupID"))
        if groupID > 0 and not mysqlCommon.query_pk_group_member(groupID, loginID):
            # 跨群皮肤不暴露是否存在（04 §10.1 统一文案）
            raise SkinServiceError("SKIN_NOT_FOUND", "皮肤不存在")

    return _publicSkin(row, _assetsFor(mysqlCommon.toIntSafe(row.get("recID"))))


def manifest(loginID: str, skinCode: str) -> dict:
    """04 §8 #39：`{skin_code, card_aspect, fallback, assets}`（assets 恒 56 条）。"""
    skin = getSkin(loginID, skinCode)
    return {
        "skin_code": skin["skin_code"],
        "card_aspect": skin["card_aspect"],
        "fallback": FALLBACK_SKIN_CODE,
        "assets": skin["assets"],
    }


# ---------------------------------------------------------------- ETag（04 §8）


def etagOf(payload: dict) -> str:
    """内容哈希前 8 位（带引号）；键序与空白不影响结果，同一内容恒等。"""
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f'"{hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]}"'


def etagMatches(headerValue: str, etag: str) -> bool:
    """`If-None-Match` 比对：容忍 `W/`、逗号列表与 `*`（RFC 7232 的常见子集）。"""
    if not headerValue or not etag:
        return False
    target = etag.strip().strip('"')
    for item in str(headerValue).split(","):
        candidate = item.strip()
        if not candidate:
            continue
        if candidate == "*":
            return True
        if candidate.startswith("W/"):
            candidate = candidate[2:].strip()
        if candidate.strip('"') == target:
            return True
    return False
