"""统一日志：控制台 + `log/poker.log` 轮转，带 requestID。

纪律：绝不记录口令、JWT 明文、验证码、数据库连接串与玩家手牌明文（01 §13.1）。

落地位置统一在 `code/backend/log/`（可用 `POKER_LOG_DIR` 覆盖）：
  log/poker.log   应用日志，按天轮转，保留 14 天（01 §13.1）
"""

import contextlib
import logging
import sys
import uuid
from contextvars import ContextVar
from logging.handlers import TimedRotatingFileHandler

from config.localSettings import settings

_LOG_FILE_NAME = "poker.log"
_BACKUP_DAYS = 14
_FORMAT = "%(asctime)s %(levelname)-7s [%(requestID)s] [%(name)s] %(message)s"
_DATEFMT = "%Y-%m-%d %H:%M:%S"

_requestID: ContextVar[str] = ContextVar("requestID", default="-")

_CONFIGURED = False

__all__ = [
    "get_logger",
    "newRequestID",
    "requestIDOf",
    "resetRequestID",
    "setRequestID",
    "setup_logging",
]


def newRequestID() -> str:
    """生成 12 位十六进制请求号（够用且不泄漏时间信息）。"""
    return uuid.uuid4().hex[:12]


def setRequestID(value: str) -> str:
    """把请求号写入当前上下文，返回旧值（finally 里还原）。"""
    return _requestID.set((value or "").strip() or "-")


def resetRequestID(token) -> None:
    with contextlib.suppress(Exception):
        _requestID.reset(token)


def requestIDOf() -> str:
    return _requestID.get()


class _RequestIDFilter(logging.Filter):
    """把上下文里的 requestID 注入日志记录；后台任务没有请求号时记 `-`。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "requestID", ""):
            record.requestID = _requestID.get()
        return True


def _file_handler(formatter: logging.Formatter) -> logging.Handler | None:
    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        handler = TimedRotatingFileHandler(
            settings.log_dir / _LOG_FILE_NAME,
            when="midnight",
            interval=1,
            backupCount=_BACKUP_DAYS,
            encoding="utf-8",
        )
    except OSError:
        # 目录只读等异常不能拖死启动；退回 stdout，由 systemd/journald 兜底
        return None
    handler.setFormatter(formatter)
    handler.addFilter(_RequestIDFilter())
    return handler


def _levelOf(name: str) -> int:
    return getattr(logging, (name or "INFO").strip().upper(), logging.INFO)


def setup_logging() -> None:
    """配置根日志器；重复调用无副作用。接管 uvicorn 的 error/access 日志。"""
    global _CONFIGURED
    if _CONFIGURED:
        return

    level = _levelOf(settings.log_level_value)
    formatter = logging.Formatter(fmt=_FORMAT, datefmt=_DATEFMT)

    streamHandler = logging.StreamHandler(sys.stdout)
    streamHandler.setFormatter(formatter)
    streamHandler.addFilter(_RequestIDFilter())

    handlers: list[logging.Handler] = [streamHandler]
    fileHandler = _file_handler(formatter)
    if fileHandler is not None:
        handlers.append(fileHandler)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers = handlers

    # uvicorn 的日志走同一套 handler（否则 access log 会绕过 requestID）
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
