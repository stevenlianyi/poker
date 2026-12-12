"""杂项公共函数：时间、JSON、脱敏与分页收敛。

本文件只放与业务无关、上下游都能用的零碎工具，不放规则、数据库访问与 HTTP 代码。

时间口径（01 §8.3）：
  - 库内时间列一律 `VARCHAR(16)`，格式 `YYYYMMDDHHMMSS`（Asia/Shanghai）→ `getTime()`
  - 人类可读时间 `YYYY-MM-DD HH:MM:SS` → `nowYMDHMS()`
  - 对外输出 ISO 8601（+08:00）→ `ymdhmsToIso()`
业务代码禁止自行 `datetime.now()` 拼库时间，统一走这里。
"""

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import config.basicSettings as basicSettings

_DB_TIME_FORMAT = "%Y%m%d%H%M%S"
_HUMAN_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

_logger = logging.getLogger("poker.misc")


def _buildTimezone():
    """东八区：优先 tzdata，缺失时退化为固定 +08:00（无夏令时，足够本项目）。"""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("Asia/Shanghai")
    except Exception:  # noqa: BLE001 缺 tzdata 时不能拖死导入
        return timezone(timedelta(hours=8))


_TZ = _buildTimezone()

__all__ = [
    "addTime",
    "clampLimit",
    "diffTime",
    "getHumanTimeStamp",
    "getTime",
    "isoToYmdhms",
    "jsonDumps",
    "jsonLoads",
    "maskLogin",
    "nowDb",
    "nowYMDHMS",
    "parseYmdhms",
    "ymdhmsToIso",
]


# ---------- 时间 ----------


def nowDb() -> datetime:
    """当前时间（Asia/Shanghai，带时区）。"""
    return datetime.now(_TZ)


def nowYMDHMS() -> str:
    """人类可读时间：`YYYY-MM-DD HH:MM:SS`（日志、页面展示）。"""
    return nowDb().strftime(_HUMAN_TIME_FORMAT)


def getHumanTimeStamp() -> str:
    """`nowYMDHMS()` 的别名：生成器（database/mysqlCodeGenerator.py）按此名取文件头日期。"""
    return nowYMDHMS()


def getTime() -> str:
    """库时间：`YYYYMMDDHHMMSS`（14 位，落 VARCHAR(16)）。"""
    return nowDb().strftime(_DB_TIME_FORMAT)


def parseYmdhms(ymdhms: str) -> datetime | None:
    """解析 14 位库时间，失败返回 None（调用方自行兜底）。"""
    text = (ymdhms or "").strip()
    if len(text) < 14:
        return None
    try:
        return datetime.strptime(text[:14], _DB_TIME_FORMAT).replace(tzinfo=_TZ)
    except ValueError:
        return None


def ymdhmsToIso(ymdhms: str) -> str:
    """库时间 -> ISO 8601（带 +08:00）；非法输入原样返回，避免接口 500。"""
    moment = parseYmdhms(ymdhms)
    if moment is None:
        return ymdhms or ""
    return moment.isoformat(timespec="seconds")


def isoToYmdhms(isoText: str) -> str:
    """ISO 8601 -> 库时间；解析失败返回空串。"""
    text = (isoText or "").strip()
    if not text:
        return ""
    if len(text) == 14 and text.isdigit():
        return text
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_TZ)
    return moment.astimezone(_TZ).strftime(_DB_TIME_FORMAT)


def addTime(ymdhms: str, seconds: int) -> str:
    """库时间加减秒数，返回库时间；解析失败返回空串。"""
    moment = parseYmdhms(ymdhms)
    if moment is None:
        return ""
    return (moment + timedelta(seconds=int(seconds))).strftime(_DB_TIME_FORMAT)


def diffTime(beginYMDHMS: str, endYMDHMS: str) -> int:
    """两个库时间相差秒数（end - begin）；任一非法返回 0。"""
    begin = parseYmdhms(beginYMDHMS)
    end = parseYmdhms(endYMDHMS)
    if begin is None or end is None:
        return 0
    return int((end - begin).total_seconds())


# ---------- JSON ----------


def jsonDumps(value: Any) -> str:
    """写库用的紧凑 JSON：保留中文，不转义，不带多余空格。"""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def jsonLoads(text: Any, default: Any = None) -> Any:
    """容错解析：失败返回 default（dict 默认 {}、list 默认 []），并记 warning。

    02 §5 要求读取侧「解析失败不使整个接口 500」，故此处不抛异常。
    """
    if default is None:
        default = {}
    if text is None or text == "":
        return default
    if isinstance(text, (dict, list)):
        return text
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        _logger.warning("JSON 解析失败，已按默认值返回：%.80s", text)
        return default


# ---------- 脱敏与分页 ----------


def maskLogin(loginID: Any) -> str:
    """登录号脱敏（日志用）：手机号保留前 3 后 4，其余中间打星。"""
    text = str(loginID or "").strip()
    if not text:
        return ""
    if len(text) <= 4:
        return "****"
    if len(text) >= 11 and text.isdigit():
        return f"{text[:3]}****{text[-4:]}"
    keep = max(1, len(text) // 4)
    return f"{text[:keep]}****{text[-keep:]}"


def clampLimit(limitNum: Any, default: int = 0, maxNum: int = 0) -> int:
    """分页上限收敛：<=0 用默认值，超过 maxNum 截断，非数字回落到默认值。"""
    if not default:
        default = basicSettings.DEFAULT_PAGE_LIMIT
    if not maxNum:
        maxNum = basicSettings.MAX_PAGE_LIMIT
    try:
        value = int(limitNum)
    except (TypeError, ValueError):
        return default
    if value <= 0:
        return default
    return min(value, maxNum)
