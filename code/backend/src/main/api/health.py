"""`GET /api/health`：探活（01 §13.2、04 §8A）。

S1 只回报进程自身状态；`db` / `account_service` 探活在 S2 / S3 接入后补齐，
届时按 01 §13.2 的三态口径返回（MySQL 不可用或结构版本缺失 -> 503）。
"""

import time

from fastapi import APIRouter

from config.basicSettings import VERSION
from common.miscCommon import nowDb
from realtime.manager import room_manager

router = APIRouter(tags=["health"])

_STARTED_AT = time.time()


@router.get("/health", summary="健康检查")
def health() -> dict:
    return {
        "ok": True,
        "version": VERSION,
        "time": nowDb().isoformat(timespec="seconds"),
        # 房间数取内存注册表（04 §8A）：不查库、不影响探活耗时
        "rooms": {"active": room_manager.active_count(), "playing": room_manager.playing_count()},
        "uptime_seconds": int(time.time() - _STARTED_AT),
    }
