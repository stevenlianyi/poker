"""房间注册表：`room_code → RoomActor`（01 §10、04 §9）。

单进程内存实现（`--workers 1` 是硬约束，01 §9.2）：
  - `get_or_create` 按需建演员：优先用内存里已有的，其次用 `pk_room` + 快照恢复元信息
    （座位/观战/连接**不恢复**——那些只在内存，进程重启后由启动清理统一收桌）；
  - `recover_on_startup` 在 lifespan 里执行一次：把残留的 OPEN/PLAYING 房置为 CLOSED、
    未收口场次置 ABORTED，避免「能进不能玩」的幽灵房；
  - 预留 `RoomStore` 语义：将来要多进程时把本类换成 Redis 实现即可，其余代码不动。

本层不碰 SQL：启动清理经 `realtime/persist.py`，符合「realtime 只经 persist 落库」的纪律。
"""

from __future__ import annotations

from starlette.concurrency import run_in_threadpool

from common.loggingCommon import get_logger
from realtime import persist
from realtime.room import STATUS_PLAYING, RoomActor

logger = get_logger("poker.manager")

__all__ = ["RoomManager", "room_manager"]


class RoomManager:
    def __init__(self) -> None:
        self._actors: dict[str, RoomActor] = {}

    # ---------------------------------------------------------------- 查找

    def get(self, code: str) -> RoomActor | None:
        return self._actors.get((code or "").strip())

    def get_by_room_id(self, room_id: int) -> RoomActor | None:
        """按 `pk_room.recID` 取演员（REST 详情/聊天只有 room_id，没有邀请码）。"""
        target = int(room_id or 0)
        if target <= 0:
            return None
        for actor in self._actors.values():
            if actor.room_id == target:
                return actor
        return None

    def codes(self) -> list[str]:
        return list(self._actors.keys())

    def active_count(self) -> int:
        return len(self._actors)

    def playing_count(self) -> int:
        return sum(1 for actor in self._actors.values() if actor.status == STATUS_PLAYING)

    def live_counts(self, code: str) -> tuple[int, int]:
        """REST 大厅用的实时计数：`(seated, spectators)`；不在内存的房回 (0,0)。"""
        actor = self.get(code)
        if actor is None:
            return 0, 0
        return actor.live_counts()

    def is_participant(self, code: str, login_id: str) -> bool:
        actor = self.get(code)
        return bool(actor is not None and actor.isParticipant(login_id))

    # ---------------------------------------------------------------- 创建/移除

    def get_or_create(self, meta: dict) -> RoomActor:
        """按房间元信息取演员；不存在则创建（幂等）。

        创建过程没有 `await`，在单事件循环里天然串行，不需要额外的全局锁。
        """
        code = str(meta.get("room_code") or "").strip()
        actor = self._actors.get(code)
        if actor is not None:
            # 元信息可能被改（房主关房后复用码不会发生，但模板名/观战开关以最新为准）
            actor.guest_allow = bool(meta.get("guest_allow", actor.guest_allow))
            actor.spectate_allow = bool(meta.get("spectate_allow", actor.spectate_allow))
            return actor

        actor = RoomActor(
            room_id=meta.get("room_id") or 0,
            room_code=code,
            room_name=str(meta.get("room_name") or ""),
            host_login_id=str(meta.get("host_login_id") or ""),
            group_id=meta.get("group_id") or 0,
            group_code=str(meta.get("group_code") or ""),
            group_name=str(meta.get("group_name") or ""),
            rule_family_code=str(meta.get("rule_family_code") or ""),
            rule_family_name=str(meta.get("rule_family_name") or ""),
            template_id=meta.get("template_id") or 0,
            template_name=str(meta.get("template_name") or ""),
            rule_snapshot=meta.get("rule_snapshot") or {},
            guest_allow=bool(meta.get("guest_allow", True)),
            spectate_allow=bool(meta.get("spectate_allow", True)),
        )
        self._actors[code] = actor
        logger.info("房间演员创建 code=%s room=%s host=%s", code, actor.room_id, actor.host_login_id)
        return actor

    def remove(self, code: str) -> None:
        actor = self._actors.pop((code or "").strip(), None)
        if actor is None:
            return
        actor.dispose()
        logger.info("房间演员销毁 code=%s", code)

    def reset(self) -> None:
        """清空注册表（仅测试与进程关停使用）：不落库、不广播。"""
        for code in list(self._actors):
            self.remove(code)

    # ---------------------------------------------------------------- 启动恢复

    async def recover_on_startup(self) -> dict:
        """进程启动清理（S6 验收：重启后不得留幽灵房）。

        结果形如 `{"rooms": 2, "games": 1, "failed": 0}`；数据库不可用时只记 WARNING，
        绝不阻断进程启动（01 §13.2 的容错口径）。
        """
        self.reset()
        try:
            result = await run_in_threadpool(persist.close_stale_rooms)
        except Exception as error:  # noqa: BLE001 启动期数据库不可用不能让服务起不来
            logger.warning("启动清理异常，跳过残留房处理：%s", error)
            return {"rooms": 0, "games": 0, "failed": 0}
        logger.info(
            "启动清理结果：关闭残留房 %s 个，中断场次 %s 个，失败 %s 个",
            result.get("rooms", 0),
            result.get("games", 0),
            result.get("failed", 0),
        )
        return result


room_manager = RoomManager()
