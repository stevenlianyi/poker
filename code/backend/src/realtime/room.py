"""房间演员（RoomActor）：座位、连接、观战、聊天、seq、限时框架（01 §10、04 §9）。

单进程内存 + `asyncio.Lock` 串行化所有状态变更；不引入 Redis、不做跨进程共享（01 §9.2）。

S6 口径：
  - 身份统一 `loginID`；同一账号可多连接（`dict[login_id, list[WebSocket]]`），动作只认座位；
  - 4 个固定座位，按先到先得占座（好友局不抽座）；`seat.take` 可指定座位；
  - 观战以 `login_id` 为键**一人一目标**，每座 10 人、全房 40 人，连接全断后保留 60 秒；
  - 聊天 5 秒 3 条、单条 200 字，落 `pk_room_message`；
  - `seq` 房间级单调递增，环形缓冲最近 200 条事件，重连时按 `last_seq` 补增量；
  - 出牌限时只做**框架**：`enabled=false` 时不建计时器、`deadline` 恒 null；
    到点也**绝不自动出牌**（S6 无引擎，`_turn_timeout` 只记日志）；
  - 落库一律 `run_in_threadpool(persist.*)`；收尾类写入失败上抛 `CLOSE_FAILED`，
    内存房态保持不变，避免「内存已关、库里还开」。
"""

from __future__ import annotations

import asyncio
import random
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field

from starlette.concurrency import run_in_threadpool

from common.bizCommon import BizError
from common.loggingCommon import get_logger
from config.basicSettings import CHAT_MAX_LENGTH, DEFAULT_SPECTATE_LIMIT_PER_SEAT
from config.localSettings import settings
from game.base import EngineContext, EngineError
from game.families import registry
from processor import groupService, roomService, ruleService
from realtime import persist
from realtime.snapshot import buildSnapshot
from schemas.ws import make_message, ws_message_of

logger = get_logger("poker.room.realtime")

# 牌桌运行态（04 §9.6）：与 pk_room.roomStatus 是两层口径，映射固定
STATUS_WAITING = "waiting"
STATUS_PLAYING = "playing"
STATUS_SETTLED = "settled"
STATUS_FINISHED = "finished"
STATUS_CLOSED = "closed"

ROOM_STATUS_OF = {
    STATUS_WAITING: roomService.ROOM_OPEN,
    STATUS_PLAYING: roomService.ROOM_PLAYING,
    STATUS_SETTLED: roomService.ROOM_OPEN,
    STATUS_FINISHED: roomService.ROOM_CLOSED,
    STATUS_CLOSED: roomService.ROOM_CLOSED,
}

# 事件环形缓冲：最近 200 条（04 §9.7）
EVENT_BUFFER_SIZE = 200

SEAT_COUNT = 4


def _maskName(loginID: str) -> str:
    """昵称为空时的兜底展示：手机号打码，不把整号发给全房。"""
    text = (loginID or "").strip()
    if len(text) <= 7:
        return text
    return f"{text[:3]}****{text[-4:]}"


def _notReadyMessage(seatIndexes: list[int]) -> str:
    """`NOT_READY` 文案：带上未准备的座位号（对外 1 起，与界面「座位 N」一致）。"""
    labels = "、".join(str(index + 1) for index in sorted(seatIndexes))
    return f"还有玩家没有点准备：座位 {labels}"


@dataclass
class PlayerSlot:
    seat: int
    login_id: str
    display_name: str
    is_guest: bool = False
    connected: bool = True
    join_order: int = 0


@dataclass
class SpectateBinding:
    """观战绑定（一人一目标）：切换目标即把名额从旧目标转到新目标（04 §9.8）。"""

    target_login_id: str
    target_seat: int | None = None
    reserve_until: float = 0.0


@dataclass
class ChatBucket:
    """聊天令牌桶：`window` 秒内最多 `limit` 条（04 §9.9）。"""

    stamps: list[float] = field(default_factory=list)

    def allow(self, window: int, limit: int) -> bool:
        now = time.time()
        self.stamps = [stamp for stamp in self.stamps if now - stamp < window]
        if len(self.stamps) >= limit:
            return False
        self.stamps.append(now)
        return True


class RoomActor:
    def __init__(
        self,
        room_id: int,
        room_code: str,
        room_name: str,
        host_login_id: str,
        group_id: int,
        group_code: str = "",
        group_name: str = "",
        rule_family_code: str = "",
        rule_family_name: str = "",
        template_id: int = 0,
        template_name: str = "",
        rule_snapshot: dict | None = None,
        guest_allow: bool = True,
        spectate_allow: bool = True,
    ):
        self.room_id = int(room_id)
        self.code = (room_code or "").strip()
        self.name = room_name or ""
        self.host_login_id = host_login_id or ""
        self.group_id = int(group_id or 0)
        self.group_code = group_code or ""
        self.group_name = group_name or ""
        self.rule_family_code = rule_family_code or ""
        self.rule_family_name = rule_family_name or ""
        self.template_id = int(template_id or 0)
        self.template_name = template_name or ""
        self.rule_snapshot = rule_snapshot if isinstance(rule_snapshot, dict) else {}
        self.guest_allow = bool(guest_allow)
        self.spectate_allow = bool(spectate_allow)

        # 4 个固定座位 + 按 loginID 的连接列表（同账号多标签页互不影响推送）
        self.slots: list[PlayerSlot | None] = [None] * SEAT_COUNT
        self._join_seq = 0  # 入座序号：第 1/4 位固定座位，第 2/3 位可选座
        self.conns: dict[str, list[object]] = {}
        self.lock = asyncio.Lock()

        self.status = STATUS_WAITING
        # 房主收摊后为 True：WS 循环据此结束，避免连接挂在已销毁的演员上
        self.closed = False
        # 本场已收场（不再接受开新局），与 closed 分开是为将来「打满先看结算再收连接」预留
        self.finalized = False
        self._closedInDb = False

        # 准备状态用集合存 loginID：座位被回收时一并丢弃，不会留下「幽灵已准备」
        self.ready: set[str] = set()
        self._names: dict[str, str] = {}
        self._roles: dict[str, str] = {}
        self._guests: dict[str, bool] = {}

        # 观战：login_id → 绑定；退避保留计时按 loginID 单独排队
        self.spectators: dict[str, SpectateBinding] = {}
        self._spectate_tasks: dict[str, asyncio.Task] = {}

        # 聊天频控：按连接（loginID）计
        self._chat_buckets: dict[str, ChatBucket] = defaultdict(ChatBucket)

        # 房间级 seq + 事件环形缓冲（重连补增量）
        self.seq = 0
        self._events: deque[dict] = deque(maxlen=EVENT_BUFFER_SIZE)

        # 出牌限时（默认关闭）：只做框架，关闭时 deadline 恒 null 且不建定时器
        self.turn_timeout: dict = {"enabled": False, "seconds": 0}
        self.deadline: float | None = None
        self.turn: int | None = None
        self._turn_gen = 0
        self._turn_task: asyncio.Task | None = None
        # U7：亮主窗口是否打开（共享 deadline / 到点自动不亮主）
        self._bid_window_open = False

        # 引擎接入点：S8 起 `game.start` 建引擎并写 pk_game；`game_id/seed` 与引擎同源
        self.engine = None
        self.game_id = 0
        self.seed = 0
        # 本局不可变事件日志（落 pk_game_round.eventsJson，{seq, seat, action, cards, ts}）
        self.round_events: list[dict] = []
        self.last_result: dict | None = None

    # ---------------------------------------------------------------- 座位与身份

    def slot_of_login(self, login_id: str) -> PlayerSlot | None:
        for slot in self.slots:
            if slot is not None and slot.login_id == login_id:
                return slot
        return None

    def seat_of_login(self, login_id: str) -> int | None:
        slot = self.slot_of_login(login_id)
        return slot.seat if slot is not None else None

    def player_count(self) -> int:
        return sum(1 for slot in self.slots if slot is not None)

    def free_seats(self) -> list[int]:
        return [seat for seat in range(SEAT_COUNT) if self.slots[seat] is None]

    def canPickSeat(self, login_id: str) -> bool:
        """等待阶段只有第 2、3 位入座者可换座；第 1/4 位固定。"""
        if self.status != STATUS_WAITING:
            return False
        slot = self.slot_of_login(login_id)
        return slot is not None and slot.join_order in (2, 3)

    def live_counts(self) -> tuple[int, int]:
        """给 REST 大厅用的只读计数（不暴露任何可变房态）。"""
        return self.player_count(), self.spectator_count()

    def remember(self, login_id: str, display_name: str, member_role: str = "", is_member: bool = True) -> None:
        """记住握手时的昵称/群角色：收桌权限与播报只读这份缓存（不再回查库）。"""
        if not login_id:
            return
        self._names[login_id] = (display_name or "").strip() or _maskName(login_id)
        self._roles[login_id] = (member_role or "").strip()
        self._guests[login_id] = (not is_member) and login_id != self.host_login_id

    def displayNameOf(self, login_id: str) -> str:
        slot = self.slot_of_login(login_id)
        if slot is not None:
            return slot.display_name
        return self._names.get(login_id or "") or _maskName(login_id)

    def isGuest(self, login_id: str) -> bool:
        if not login_id or login_id == self.host_login_id:
            return False
        return bool(self._guests.get(login_id, True))

    def roleOf(self, login_id: str) -> str:
        return self._roles.get(login_id or "", "")

    def canEndRoom(self, login_id: str) -> bool:
        """房主，或房间所属群的 OWNER/ADMIN；**不要求入座**（04 §6、§9.10）。"""
        if not login_id:
            return False
        if login_id == self.host_login_id:
            return True
        return self.roleOf(login_id) in groupService.MANAGE_ROLES

    def isParticipant(self, login_id: str) -> bool:
        """房内参与者：在座、有连接、或占着观战名额。"""
        if not login_id:
            return False
        if self.slot_of_login(login_id) is not None:
            return True
        if login_id in self.conns:
            return True
        return login_id in self.spectators

    def takeSeat(self, login_id: str, seat: int | None = None) -> str:
        """占座：返回 `ok` / `taken` / `full` / `invalid`（不改连接与观战绑定）。"""
        if seat is not None:
            try:
                index = int(seat)
            except (TypeError, ValueError):
                return "invalid"
            if index < 0 or index >= SEAT_COUNT:
                return "invalid"
            if self.slots[index] is not None:
                return "taken"
        else:
            free = self.free_seats()
            if not free:
                return "full"
            index = free[0]
        self._join_seq += 1
        self.slots[index] = PlayerSlot(
            seat=index,
            login_id=login_id,
            display_name=self.displayNameOf(login_id),
            is_guest=self.isGuest(login_id),
            connected=login_id in self.conns,
            join_order=self._join_seq,
        )
        self.ready.discard(login_id)
        return "ok"

    # ---------------------------------------------------------------- 连接

    def attach(self, login_id: str, websocket) -> None:
        conns = self.conns.setdefault(login_id, [])
        if websocket not in conns:
            conns.append(websocket)
        slot = self.slot_of_login(login_id)
        if slot is not None:
            slot.connected = True
        binding = self.spectators.get(login_id)
        if binding is not None:
            self._cancelSpectateTimer(login_id)
            binding.reserve_until = 0.0
            binding.target_seat = self.seat_of_login(binding.target_login_id)

    def detach(self, login_id: str, websocket=None) -> None:
        """断开一个连接；该账号已无任何连接时只标记掉线，座位长期保留。"""
        if websocket is None:
            self.conns.pop(login_id, None)
        else:
            conns = self.conns.get(login_id)
            if conns:
                if websocket in conns:
                    conns.remove(websocket)
                if not conns:
                    self.conns.pop(login_id, None)
        if login_id in self.conns:
            return
        slot = self.slot_of_login(login_id)
        if slot is not None:
            slot.connected = False
            return
        binding = self.spectators.get(login_id)
        if binding is not None:
            seconds = max(0, int(settings.spectate_reserve_seconds or 0))
            binding.reserve_until = time.time() + seconds
            self._cancelSpectateTimer(login_id)
            if seconds > 0:
                self._spectate_tasks[login_id] = asyncio.create_task(
                    self._spectateReserve(login_id, seconds)
                )

    # ---------------------------------------------------------------- 发送与 seq

    def _envelope(self, msg_type: str, data: dict | None, memorable: bool = False) -> dict:
        """分配房间级 `seq` 并拼信封；`memorable=True` 的进环形缓冲供重连补增量。"""
        self.seq += 1
        payload = make_message(msg_type, data if data is not None else {}, seq=self.seq)
        if memorable:
            self._events.append({"seq": self.seq, "type": msg_type, "data": payload["data"]})
        return payload

    def envelope(self, msg_type: str, data: dict | None = None, memorable: bool = False) -> dict:
        """`_envelope` 的公开别名（握手阶段由 `main/ws.py` 拼 `room.welcome`）。"""
        return self._envelope(msg_type, data, memorable)

    async def send(self, login_id: str, message: dict) -> None:
        conns = self.conns.get(login_id)
        if not conns:
            return
        for websocket in list(conns):
            try:
                await websocket.send_json(message)
            except Exception as error:  # noqa: BLE001 连接级异常（含 WebSocketDisconnect）不得中断对其余连接的广播
                logger.warning(
                    "发送失败，连接可能已断开 room=%s login=%s: %s", self.code, login_id, error
                )
                if websocket in conns:
                    conns.remove(websocket)
                if not conns:
                    self.conns.pop(login_id, None)

    async def broadcast(self, message: dict, exclude: str | None = None) -> None:
        for login_id in list(self.conns.keys()):
            if login_id == exclude:
                continue
            await self.send(login_id, message)

    async def emit(self, msg_type: str, data: dict) -> None:
        """广播一条事件/播报并记入环形缓冲（04 §9.7 的 `state.delta` 来源）。"""
        await self.broadcast(self._envelope(msg_type, data, memorable=True))

    async def sendError(self, login_id: str, code: str, message: str = "") -> None:
        await self.send(
            login_id,
            self._envelope("error", {"code": code, "message": ws_message_of(code, message)}),
        )

    async def pushSnapshotTo(self, login_id: str) -> None:
        seat = self.seat_of_login(login_id)
        await self.send(
            login_id, self._envelope("state.snapshot", buildSnapshot(self, seat, login_id))
        )

    async def pushAll(self) -> None:
        for login_id in list(self.conns.keys()):
            try:
                await self.pushSnapshotTo(login_id)
            except Exception as error:  # noqa: BLE001 单个连接的快照失败不得饿死其余玩家
                logger.error("推送快照失败 room=%s login=%s: %s", self.code, login_id, error)

    def buildDelta(self, last_seq: int) -> dict | None:
        """`last_seq` 命中环形缓冲时给出增量；过旧/无增量返回 None（→ 整包快照）。"""
        if last_seq is None or last_seq < 0 or last_seq > self.seq:
            return None
        if not self._events:
            return None
        first = self._events[0]["seq"]
        if last_seq + 1 < first:
            return None
        events = [item for item in self._events if item["seq"] > last_seq]
        if not events:
            return None
        return {"from_seq": last_seq + 1, "to_seq": self.seq, "events": events}

    # ---------------------------------------------------------------- 观战

    def viewerCountOf(self, target_login_id: str) -> int:
        return sum(
            1 for binding in self.spectators.values() if binding.target_login_id == target_login_id
        )

    def spectator_count(self) -> int:
        return len(self.spectators)

    def observerCount(self) -> int:
        """无座连接数（按 loginID 去重）：包括已选目标和还没选目标的观战者。

        握手时的「每房 40 人」上限用它判定——只数已绑定的 `spectators` 会让
        没选目标的观战者绕过上限（04 §9.8）。
        """
        return sum(1 for login_id in self.conns if self.slot_of_login(login_id) is None)

    def spectator_counts(self) -> list[int]:
        return [
            self.viewerCountOf(slot.login_id) if slot is not None else 0 for slot in self.slots
        ]

    def spectateOf(self, login_id: str) -> dict | None:
        binding = self.spectators.get(login_id or "")
        if binding is None:
            return None
        seat = self.seat_of_login(binding.target_login_id)
        return {
            "target_login_id": binding.target_login_id,
            "target_seat": seat,
            "viewer_count": self.viewerCountOf(binding.target_login_id),
            "limit_per_seat": DEFAULT_SPECTATE_LIMIT_PER_SEAT,
        }

    def _cancelSpectateTimer(self, login_id: str) -> None:
        task = self._spectate_tasks.pop(login_id, None)
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()

    async def _spectateReserve(self, login_id: str, seconds: int) -> None:
        await asyncio.sleep(max(0, seconds))
        async with self.lock:
            self._spectate_tasks.pop(login_id, None)
            if login_id in self.conns:
                return
            if login_id not in self.spectators:
                return
            await self._releaseSpectate(login_id, broadcast=True)
            logger.info("观战名额保留到期释放 room=%s login=%s", self.code, login_id)

    async def _releaseSpectate(self, login_id: str, broadcast: bool = True) -> bool:
        binding = self.spectators.pop(login_id, None)
        self._cancelSpectateTimer(login_id)
        if binding is None:
            return False
        if broadcast:
            await self._broadcastSpectate(binding.target_login_id)
        return True

    async def _broadcastSpectate(self, target_login_id: str) -> None:
        await self.emit(
            "event.spectate_changed",
            {
                "target_login_id": target_login_id,
                "target_seat": self.seat_of_login(target_login_id),
                "viewer_count": self.viewerCountOf(target_login_id),
                "seat_viewer_counts": self.spectator_counts(),
            },
        )

    async def setSpectateTarget(self, login_id: str, seat) -> None:
        """选择/切换/取消观战目标（04 §9.3、§9.8）。"""
        if self.slot_of_login(login_id) is not None:
            await self.sendError(login_id, "SPECTATE_NOT_ALLOWED")
            return
        if not self.spectate_allow:
            await self.sendError(login_id, "SPECTATE_NOT_ALLOWED", "该牌桌未开放观战")
            return

        if seat is None:
            if await self._releaseSpectate(login_id, broadcast=True):
                await self.pushSnapshotTo(login_id)
            else:
                await self.sendError(login_id, "SPECTATE_TARGET_INVALID", "你还没有选择观战对象")
            return

        try:
            target_seat = int(seat)
        except (TypeError, ValueError):
            target_seat = -1
        if target_seat < 0 or target_seat >= SEAT_COUNT:
            await self.sendError(login_id, "SPECTATE_TARGET_INVALID", "这个座位不存在")
            return
        target = self.slots[target_seat]
        if target is None:
            await self.sendError(login_id, "SPECTATE_TARGET_INVALID", "这个位置还没人，换一个吧")
            return

        existing = self.spectators.get(login_id)
        if existing is not None and existing.target_login_id == target.login_id:
            await self.pushSnapshotTo(login_id)  # 幂等
            return

        used = sum(
            1
            for viewer, binding in self.spectators.items()
            if viewer != login_id and binding.target_login_id == target.login_id
        )
        if used >= settings.spectate_limit_per_seat:
            await self.sendError(
                login_id,
                "SPECTATE_TARGET_FULL",
                f"该玩家已有 {settings.spectate_limit_per_seat} 人围观，请选择其他玩家",
            )
            return

        old_target = existing.target_login_id if existing is not None else ""
        self.spectators[login_id] = SpectateBinding(
            target_login_id=target.login_id, target_seat=target_seat
        )
        self._cancelSpectateTimer(login_id)
        if old_target:
            await self._broadcastSpectate(old_target)
        await self._broadcastSpectate(target.login_id)
        await self.pushSnapshotTo(login_id)
        logger.info(
            "观战切换 room=%s login=%s target=%s(%s)",
            self.code,
            login_id,
            target.login_id,
            target_seat,
        )

    def _releaseSpectators(self) -> None:
        for login_id in list(self.spectators):
            self._cancelSpectateTimer(login_id)
        self.spectators.clear()

    # ---------------------------------------------------------------- 座位释放

    async def _releaseSeat(self, seat: int, reason: str = "leave") -> None:
        """清座：丢准备状态、断开指向该座的观战绑定、广播 seat_changed（seat=null）。"""
        slot = self.slots[seat]
        if slot is None:
            return
        target_login_id = slot.login_id
        self.slots[seat] = None
        self.ready.discard(target_login_id)
        affected = [
            viewer
            for viewer, binding in self.spectators.items()
            if binding.target_login_id == target_login_id
        ]
        for viewer in affected:
            self.spectators.pop(viewer, None)
            self._cancelSpectateTimer(viewer)
        await self.emit(
            "event.seat_changed",
            {
                "seat": None,
                "login_id": target_login_id,
                "display_name": slot.display_name,
                "is_guest": bool(slot.is_guest),
                "connected": False,
                "reason": reason,
            },
        )
        if affected:
            await self.emit(
                "event.spectate_changed",
                {
                    "target_login_id": target_login_id,
                    "target_seat": None,
                    "viewer_count": 0,
                    "seat_viewer_counts": self.spectator_counts(),
                },
            )
        await self.pushAll()

    # ---------------------------------------------------------------- 落库（线程池）

    async def _persist(self, func, *args, required: bool = False):
        try:
            return await run_in_threadpool(func, *args)
        except Exception as error:  # noqa: BLE001 落库失败不能拖垮牌局
            logger.error(
                "落库失败 room=%s func=%s: %s",
                self.code,
                getattr(func, "__name__", str(func)),
                error,
            )
            if required:
                if isinstance(error, persist.PersistError):
                    raise
                raise persist.PersistError("DB_WRITE_FAILED", "数据保存失败，请重试", 500)
            return None

    async def systemChat(self, content: str) -> None:
        """系统播报：落 `pk_room_message`（`loginID=NULL`、`kind='system'`）后广播。"""
        record = await self._persist(
            persist.save_system_message, self.room_id, self.group_id, content
        )
        if record is None:
            return
        await self.emit("chat.message", record)

    # ---------------------------------------------------------------- 消息入口

    async def handle(self, login_id: str, envelope: dict) -> None:
        msg_type = str(envelope.get("type") or "")
        data = envelope.get("data") or {}
        if msg_type == "ping":
            await self.send(login_id, self._envelope("pong", {}))
            return
        # 服务端收包时间：统一在这里记录，亮主同时竞拍按它比较同权重先后（07 §1.3）
        received_at = time.time()
        if self.closed:
            await self.sendError(login_id, "ROOM_CLOSED")
            return

        async with self.lock:
            if msg_type == "state.resync":
                await self._resync(login_id, data)
            elif msg_type == "seat.take":
                await self._takeSeat(login_id, data)
            elif msg_type == "seat.leave":
                await self._leaveSeat(login_id)
            elif msg_type == "seat.ready":
                await self._toggleReady(login_id, data)
            elif msg_type == "game.start":
                await self._startGame(login_id, data)
            elif msg_type == "game.action":
                await self._action(login_id, data, received_at)
            elif msg_type == "game.next":
                await self._nextRound(login_id)
            elif msg_type in ("chat.send", "room.chat"):
                await self._chat(login_id, data)
            elif msg_type in ("room.close", "game.finish"):
                await self.closeByUser(login_id)
            elif msg_type == "spectate.target":
                await self.setSpectateTarget(login_id, data.get("seat"))
            else:
                await self.sendError(login_id, "UNKNOWN_TYPE", f"不认识的消息类型：{msg_type}")

    async def _resync(self, login_id: str, data: dict) -> None:
        """`state.resync{last_seq}`：缓冲命中给 `state.delta`，否则整包快照（04 §9.7）。"""
        raw = data.get("last_seq", data.get("lastSeq"))
        last_seq: int | None = None
        try:
            last_seq = int(raw) if raw is not None else None
        except (TypeError, ValueError):
            last_seq = None
        delta = self.buildDelta(last_seq) if last_seq is not None else None
        if delta is not None:
            await self.send(login_id, self._envelope("state.delta", delta))
            return
        await self.pushSnapshotTo(login_id)

    # ---------------------------------------------------------------- 座位消息

    async def _takeSeat(self, login_id: str, data: dict) -> None:
        if self.status in (STATUS_PLAYING,):
            await self.sendError(login_id, "PLAYING", "牌局进行中，座位已锁定")
            return
        if self.isGuest(login_id) and not self.guest_allow:
            await self.sendError(login_id, "ROOM_GUEST_FORBIDDEN")
            return
        requested = data.get("seat")
        existing = self.slot_of_login(login_id)
        if existing is not None:
            # 等待阶段第 2/3 位可换到空座；第 1/4 位固定。不带 seat 仍幂等
            if requested is None:
                await self.pushSnapshotTo(login_id)
                return
            if isinstance(requested, bool):
                await self.sendError(login_id, "SEAT_INVALID")
                return
            try:
                target = int(requested)
            except (TypeError, ValueError):
                await self.sendError(login_id, "SEAT_INVALID")
                return
            if target < 0 or target >= SEAT_COUNT:
                await self.sendError(login_id, "SEAT_INVALID")
                return
            if target == existing.seat:
                await self.pushSnapshotTo(login_id)
                return
            if self.slots[target] is not None:
                await self.sendError(login_id, "SEAT_TAKEN")
                return
            if not self.canPickSeat(login_id):
                await self.sendError(login_id, "SEAT_NOT_SELECTABLE")
                return
            oldSeat = existing.seat
            self.slots[oldSeat] = None
            existing.seat = target
            self.slots[target] = existing
            self.ready.discard(login_id)
            await self.emit(
                "event.seat_changed",
                {
                    "seat": None,
                    "login_id": login_id,
                    "display_name": existing.display_name,
                    "is_guest": bool(existing.is_guest),
                    "connected": existing.connected,
                    "reason": "leave",
                },
            )
            await self.emit(
                "event.seat_changed",
                {
                    "seat": target,
                    "login_id": login_id,
                    "display_name": existing.display_name,
                    "is_guest": bool(existing.is_guest),
                    "connected": True,
                    "reason": "join",
                },
            )
            await self.pushAll()
            return
        result = self.takeSeat(login_id, requested)
        if result == "invalid":
            await self.sendError(login_id, "SEAT_INVALID")
            return
        if result == "taken":
            await self.sendError(login_id, "SEAT_TAKEN")
            return
        if result == "full":
            await self.sendError(login_id, "ROOM_FULL")
            return
        await self._releaseSpectate(login_id, broadcast=True)
        slot = self.slot_of_login(login_id)
        await self.emit(
            "event.seat_changed",
            {
                "seat": slot.seat,
                "login_id": login_id,
                "display_name": slot.display_name,
                "is_guest": bool(slot.is_guest),
                "connected": True,
                "reason": "join",
            },
        )
        await self.pushAll()

    async def _leaveSeat(self, login_id: str) -> None:
        slot = self.slot_of_login(login_id)
        if slot is None:
            await self.sendError(login_id, "NO_SEAT")
            return
        if self.status == STATUS_PLAYING:
            await self.sendError(login_id, "PLAYING", "牌局进行中，不能离座")
            return
        await self._releaseSeat(slot.seat, reason="leave")

    async def _toggleReady(self, login_id: str, data: dict) -> None:
        slot = self.slot_of_login(login_id)
        if slot is None:
            await self.sendError(login_id, "NO_SEAT", "你还在观战，不能准备")
            return
        if self.status == STATUS_PLAYING:
            await self.sendError(login_id, "PLAYING", "牌局进行中，准备状态已锁定")
            return
        ready = data.get("ready")
        if isinstance(ready, bool):
            value = ready
        else:
            value = login_id not in self.ready
        if value:
            self.ready.add(login_id)
        else:
            self.ready.discard(login_id)
        await self.emit("event.ready_changed", {"seat": slot.seat, "ready": value})
        await self.pushAll()

    # ---------------------------------------------------------------- 开局与动作

    async def _startGame(self, login_id: str, data: dict) -> None:
        """`game.start`：房主 + 满座 + 全部准备；引擎未就绪 → `RULE_ENGINE_NOT_READY`。"""
        if self.slot_of_login(login_id) is None:
            await self.sendError(login_id, "NO_SEAT", "你在观战，不能开局")
            return
        if login_id != self.host_login_id:
            await self.sendError(login_id, "NOT_HOST")
            return
        if self.finalized or self.closed:
            await self.sendError(login_id, "ROOM_CLOSED", "这桌已经结束了，回大厅再开一桌吧")
            return
        if self.status == STATUS_PLAYING:
            await self.sendError(login_id, "PLAYING", "牌局正在进行中")
            return
        seats = [slot for slot in self.slots if slot is not None]
        if len(seats) < SEAT_COUNT:
            await self.sendError(login_id, "NOT_ENOUGH", "还差人，需要 4 位玩家都入座")
            return
        missing = [slot.seat for slot in seats if slot.login_id not in self.ready]
        if missing:
            await self.sendError(login_id, "NOT_READY", _notReadyMessage(missing))
            return

        timeoutPayload = (data or {}).get("turn_timeout")
        if isinstance(timeoutPayload, dict):
            try:
                self.applyTurnTimeout(ruleService.validateTurnTimeout(timeoutPayload))
            except BizError as error:
                await self.sendError(login_id, error.code, error.message)
                return

        plugin = registry.get(self.rule_family_code)
        if plugin is None or not plugin.ready:
            # 房间保持 waiting，不写 pk_game（验收：开局不落场次）
            await self.sendError(login_id, "RULE_ENGINE_NOT_READY")
            return
        factory = registry.engineFactory(self.rule_family_code)
        if factory is None:
            await self.sendError(login_id, "RULE_ENGINE_NOT_READY")
            return

        snapshot = dict(self.rule_snapshot or {})
        seed = random.SystemRandom().randrange(1, 2**31 - 1)
        try:
            engine = factory.from_snapshot(
                EngineContext(
                    rule_snapshot=snapshot,
                    game_id=0,
                    round_no=1,
                    seed=seed,
                    seats=tuple(self._seatContext()),
                    dealer_seat=0,
                    turn_timeout=self.turnTimeoutView(),
                )
            )
            events = engine.start()
        except EngineError as error:
            await self.sendError(login_id, error.code, error.message)
            return

        try:
            gameID = await self._persist(
                persist.start_game,
                self.room_id,
                self.group_id,
                self.rule_family_code,
                snapshot,
                seed,
                engine.session.asDict(),
                login_id,
                required=True,
            )
        except persist.PersistError:
            await self.sendError(login_id, "DB_WRITE_FAILED", "开局写入失败，请重试")
            return

        self.engine = engine
        self.game_id = int(gameID or 0)
        self.seed = seed
        self.status = STATUS_PLAYING
        self.round_events = []
        self.last_result = None
        await self._persist(persist.mark_room_playing, self.room_id, snapshot, login_id)

        await self.emit(
            "event.game_started",
            {
                "game_id": self.game_id,
                "round_no": 1,
                "rule_family_code": self.rule_family_code,
                "template_name": self.template_name,
                "turn_timeout": self.turnTimeoutView(),
                "seats": self._seatContext(),
            },
        )
        events = self._prepareEngineEvents(events, opening=True)
        await self._emitEngineEvents(events)
        await self.pushAll()
        logger.info(
            "开局 room=%s game=%s family=%s seed=%s",
            self.code,
            self.game_id,
            self.rule_family_code,
            seed,
        )

    def _seatContext(self) -> list[dict]:
        """引擎用的座位上下文（03 §5.3 `RoundContext.seats`）：只给引擎只读身份。"""
        seats = []
        for seat, slot in enumerate(self.slots):
            if slot is None:
                continue
            seats.append(
                {
                    "seat": seat,
                    "login_id": slot.login_id,
                    "display_name": slot.display_name,
                    "team_no": 0,
                }
            )
        return seats

    async def _action(self, login_id: str, data: dict, received_at: float | None = None) -> None:
        """`game.action`：交给引擎判定并推进；引擎拒绝时原样回错误码（04 §10.2）。"""
        slot = self.slot_of_login(login_id)
        if slot is None:
            await self.sendError(login_id, "NO_SEAT", "你在观战，不能操作牌局")
            return
        if self.engine is None:
            await self.sendError(login_id, "NO_ENGINE")
            return
        if self.status != STATUS_PLAYING:
            await self.sendError(login_id, "NOT_STARTED")
            return
        action = {
            "action": data.get("action"),
            "cards": data.get("cards") or [],
            "mode": data.get("mode"),
        }
        timestamp = time.time() if received_at is None else float(received_at)
        try:
            if getattr(self.engine, "family_code", "") == "shuangkou":
                events = self.engine.apply(slot.seat, action, receivedAt=timestamp)
            else:
                events = self.engine.apply(slot.seat, action)
        except EngineError as error:
            await self.sendError(login_id, error.code, error.message)
            return
        events = self._prepareEngineEvents(events)
        await self._emitEngineEvents(events)
        await self._afterEngine(events)

    async def _nextRound(self, login_id: str) -> None:
        """`game.next`：房主在 `settled` 后开下一局（04 §9.3）。"""
        if self.slot_of_login(login_id) is None:
            await self.sendError(login_id, "NO_SEAT", "你在观战，不能开下一局")
            return
        if login_id != self.host_login_id:
            await self.sendError(login_id, "NOT_HOST")
            return
        if self.engine is None:
            await self.sendError(login_id, "NO_ENGINE")
            return
        if self.status != STATUS_SETTLED:
            await self.sendError(login_id, "NOT_SETTLED", "本局还没有结算")
            return
        try:
            events = self.engine.nextRound()
        except EngineError as error:
            await self.sendError(login_id, error.code, error.message)
            return
        self.status = STATUS_PLAYING
        self.round_events = []
        self.last_result = None
        events = self._prepareEngineEvents(events, opening=True)
        await self._emitEngineEvents(events)
        await self.pushAll()

    async def _emitEngineEvents(self, events) -> None:
        """广播引擎事件并写入本局不可变日志（`seq` 与信封同源）。"""
        for event in events or ():
            seq = self.seq + 1
            await self.emit(str(event.get("type") or "event.unknown"), event.get("data") or {})
            self.round_events.append(
                {
                    "seq": seq,
                    "seat": event.get("seat"),
                    "action": str(event.get("action") or ""),
                    "cards": list(event.get("cards") or ()),
                    "ts": int(time.time()),
                }
            )

    async def _afterEngine(self, events) -> None:
        """引擎推进后的落库与房态：`SETTLE` 写局与累计，`MATCH_END` 收桌。"""
        types = {str(event.get("type") or "") for event in events or ()}
        if "event.round_settled" not in types:
            if "event.trick_settled" in types:
                await self.pushAll()
            return

        settlement = self.engine.settlement() or {}
        self.last_result = {
            "round_no": settlement.get("round_no"),
            "score_unit": settlement.get("score_unit"),
            "score_delta": settlement.get("score_delta"),
            "winner_team_no": settlement.get("winner_team_no"),
            "summary": settlement.get("summary"),
            "match_over": settlement.get("match_over"),
        }
        await self._persist(
            persist.save_round, self.game_id, self.group_id, settlement, self.round_events
        )
        await self._persist(
            persist.save_player_totals, self.game_id, self.group_id, self._playerRows()
        )
        await self._persist(
            persist.update_game_state, self.game_id, self.engine.session.asDict()
        )

        if self.engine.is_finished():
            await self._endMatch()
        else:
            self.status = STATUS_SETTLED
            await self.pushAll()

    def _teamOfSeat(self, seat: int) -> int:
        """座位阵营：升级(双扣) 由 session 给（0/2 一队、1/3 一队），其余族暂无阵营概念。"""
        session = getattr(self.engine, "session", None) if self.engine is not None else None
        resolver = getattr(session, "teamOf", None)
        if callable(resolver):
            try:
                return int(resolver(int(seat)))
            except (TypeError, ValueError):
                return 0
        return 0

    def _playerRows(self) -> list[dict]:
        """`pk_game_player` 的累计行（座位幂等键在 persist 层拼）。"""
        session = self.engine.session
        ranks = {item["seat"]: item["rank"] for item in session.ranking()}
        wins = session.winCounts()
        rows = []
        for seat, slot in enumerate(self.slots):
            if slot is None:
                continue
            rows.append(
                {
                    "seat": seat,
                    "login_id": slot.login_id,
                    "display_name": slot.display_name,
                    "team_no": self._teamOfSeat(seat),
                    "guest_flag": bool(slot.is_guest),
                    "total_score": session.totals[seat],
                    "win_count": wins[seat],
                    "final_rank": ranks.get(seat, 0),
                }
            )
        return rows

    async def _endMatch(self) -> None:
        """`MATCH_END`：广播整场结果 → `pk_game` FINISHED → 收桌（04 §9.5）。"""
        session = self.engine.session
        settlement = self.engine.settlement() or {}
        self.status = STATUS_FINISHED
        await self.emit(
            "event.game_finished",
            {
                "final": True,
                "aborted": False,
                "scores": [
                    {
                        "seat": item["seat"],
                        "name": self.displayNameOf(self.slots[item["seat"]].login_id)
                        if self.slots[item["seat"]] is not None
                        else "",
                        "team_no": self._teamOfSeat(item["seat"]),
                        "total": item["total"],
                        "rank": item["rank"],
                    }
                    for item in session.ranking()
                ],
                "reason": settlement.get("match_end_reason"),
            },
        )
        await self._persist(persist.finish_game, self.game_id)
        try:
            await self._persist(persist.close_room, self.room_id, "", required=True)
        except persist.PersistError:
            logger.error("整场结束后收桌落库失败 room=%s game=%s", self.code, self.game_id)
        logger.info(
            "整场结束 room=%s game=%s reason=%s totals=%s",
            self.code,
            self.game_id,
            settlement.get("match_end_reason"),
            session.totals,
        )
        await self.closeMemory("", final=True)

    # ---------------------------------------------------------------- 聊天

    def allowChat(self, login_id: str) -> bool:
        """聊天频控（5 秒 3 条，04 §9.9）：WS 与 REST 发言共用同一个令牌桶。"""
        return self._chat_buckets[login_id].allow(
            int(settings.chat_rate_window), int(settings.chat_rate_limit)
        )

    async def _chat(self, login_id: str, data: dict) -> None:
        try:
            content = roomService.validateChatContent(str(data.get("content", "")))
        except BizError as error:
            await self.sendError(login_id, error.code, error.message)
            return
        if len(content) > CHAT_MAX_LENGTH:  # 双保险：validateChatContent 已挡住
            await self.sendError(login_id, "CHAT_TOO_LONG")
            return
        if not self.allowChat(login_id):
            await self.sendError(login_id, "CHAT_TOO_FAST")
            return
        record = await self._persist(
            persist.save_message, self.room_id, self.group_id, login_id, "chat", content
        )
        if record is None:
            await self.sendError(login_id, "DB_WRITE_FAILED", "消息没发出去，请重试")
            return
        record["user_name"] = self.displayNameOf(login_id)
        await self.emit("chat.message", record)

    # ---------------------------------------------------------------- 收桌

    async def closeByUser(self, login_id: str, final: bool = False, reason: str = "") -> None:
        """WS 收桌（`room.close` / `game.finish`）：房主或群 OWNER/ADMIN，不要求入座。"""
        if not self.canEndRoom(login_id):
            await self.sendError(login_id, "FORBIDDEN", "只有房主、群主或群管理员可以收桌")
            return
        if self.closed:
            return
        try:
            await self._persist(persist.close_room, self.room_id, login_id, required=True)
            await self._persist(persist.abort_room_games, self.room_id)
        except persist.PersistError:
            await self.sendError(login_id, "CLOSE_FAILED")
            return
        await self.closeMemory(login_id, final=final, reason=reason)

    async def closeFromService(self, operator_login_id: str = "") -> None:
        """REST 收桌后的内存收尾：DB 已由 `roomService.closeRoom` 落库，这里只广播+回收。"""
        if self.closed:
            return
        self._closedInDb = True
        async with self.lock:
            await self.closeMemory(operator_login_id)

    async def closeMemory(self, operator_login_id: str = "", final: bool = False, reason: str = "") -> None:
        """唯一的内存收尾出口：广播 `event.room_closed` → 释放观战 → 从注册表移除（幂等）。"""
        from realtime.manager import room_manager  # 局部导入：manager 反过来依赖本模块

        if self.closed:
            return
        self.finalized = True
        self.status = STATUS_CLOSED
        self._clearTurnTimer()
        self.deadline = None
        if operator_login_id:
            name = self.displayNameOf(operator_login_id)
            label = name if operator_login_id == self.host_login_id else f"{name}（群管理员）"
            await self.systemChat(f"{label} 结束了本场牌局" if not final else "本场牌局已结束")
        await self.emit(
            "event.room_closed",
            {"room_code": self.code, "by": operator_login_id, "final": bool(final)},
        )
        self.closed = True
        self._releaseSpectators()
        room_manager.remove(self.code)
        logger.info("房间关闭 room=%s by=%s", self.code, operator_login_id or "system")

    # ---------------------------------------------------------------- 出牌限时（框架）

    def _prepareEngineEvents(self, events, opening: bool = False):
        """亮主窗口生命周期与共享 deadline 注入（U7；引擎不读时钟）。"""
        engine = self.engine
        phase = getattr(engine, "phase", None)
        if opening:
            if phase == "BID":
                self._bid_window_open = True
                self._beginBidWindow()
        elif self._bid_window_open and phase != "BID":
            self._bid_window_open = False
            self._endBidWindow()
        deadline = self.currentDeadline()
        for event in events or ():
            if not isinstance(event, dict):
                continue
            eventType = str(event.get("type") or "")
            data = event.get("data")
            if not isinstance(data, dict):
                continue
            if eventType == "event.bid_opened":
                data["deadline"] = deadline
            elif eventType == "event.phase_changed" and data.get("phase") == "bid":
                data["deadline"] = deadline
        return events

    def _beginBidWindow(self) -> None:
        """亮主窗口统一建立共享 deadline（不是逐座倒计时）；关闭时不设截止、不建定时器。"""
        self._clearTurnTimer()
        self.turn = None
        setter = getattr(self.engine, "setBidDeadline", None)
        if not self.turn_timeout.get("enabled"):
            self.deadline = None
            if callable(setter):
                setter(None)
            return
        limit = int(self.turn_timeout.get("seconds") or 0)
        if limit <= 0:
            self.deadline = None
            if callable(setter):
                setter(None)
            return
        self._turn_gen += 1
        generation = self._turn_gen
        self.deadline = time.time() + limit
        if callable(setter):
            setter(self.deadline)
        self._turn_task = asyncio.create_task(self._turnTimeout(generation, None, limit))

    def _endBidWindow(self) -> None:
        self._clearTurnTimer()
        self.deadline = None
        setter = getattr(self.engine, "setBidDeadline", None)
        if callable(setter):
            setter(None)

    def turnTimeoutView(self) -> dict:
        return {
            "enabled": bool(self.turn_timeout.get("enabled")),
            "seconds": int(self.turn_timeout.get("seconds") or 0),
        }

    def currentDeadline(self) -> float | None:
        """限时关闭时恒 null（04 §9.6、07 §0.5）。"""
        if not self.turn_timeout.get("enabled"):
            return None
        return self.deadline

    def applyTurnTimeout(self, value: dict) -> None:
        """写入本场限时（已过 `ruleService.validateTurnTimeout`，只进内存快照）。"""
        self.turn_timeout = {
            "enabled": bool(value.get("enabled")),
            "seconds": int(value.get("seconds") or 0),
        }
        snapshot = self.rule_snapshot if isinstance(self.rule_snapshot, dict) else None
        params = (snapshot or {}).get("params")
        if isinstance(params, dict):
            params["turn_timeout"] = self.turnTimeoutView()
        if not self.turn_timeout["enabled"]:
            self._clearTurnTimer()
            self.deadline = None
            setter = getattr(self.engine, "setBidDeadline", None)
            if callable(setter):
                setter(None)
        logger.info(
            "本场出牌限时 room=%s enabled=%s seconds=%s",
            self.code,
            self.turn_timeout["enabled"],
            self.turn_timeout["seconds"],
        )

    def startTurnTimer(self, seat: int, seconds: int | None = None) -> None:
        """引擎接入点：轮到 `seat` 时开计时；`enabled=false` 直接返回、不建定时器。"""
        self._clearTurnTimer()
        self.turn = seat
        if not self.turn_timeout.get("enabled"):
            self.deadline = None
            return
        limit = int(seconds if seconds is not None else self.turn_timeout.get("seconds") or 0)
        if limit <= 0:
            self.deadline = None
            return
        self._turn_gen += 1
        generation = self._turn_gen
        self.deadline = time.time() + limit
        self._turn_task = asyncio.create_task(self._turnTimeout(generation, seat, limit))

    def _clearTurnTimer(self) -> None:
        self._turn_gen += 1
        task = self._turn_task
        self._turn_task = None
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()

    async def _turnTimeout(self, generation: int, seat: int, seconds: int) -> None:
        """限时到点：亮主窗口按不亮主自动提交；其余阶段保持只记日志。"""
        await asyncio.sleep(max(0, seconds))
        if generation != self._turn_gen or self.closed:
            return
        async with self.lock:
            if generation != self._turn_gen or self.closed:
                return
            self._turn_task = None
            engine = self.engine
            if (
                seat is None
                and engine is not None
                and getattr(engine, "phase", None) == "BID"
            ):
                events = engine.autoSkipPendingBids(
                    receivedAt=time.time(), reason="turn_timeout"
                )
                self._bid_window_open = False
                self._endBidWindow()
                events = self._prepareEngineEvents(events)
                await self._emitEngineEvents(events)
                await self._afterEngine(events)
                await self.pushAll()
                return
            self.deadline = None
            logger.warning(
                "出牌限时到点 room=%s seat=%s：S6 未接入引擎，不自动出牌（等待房主收桌）",
                self.code,
                seat,
            )

    # ---------------------------------------------------------------- 销毁

    def dispose(self) -> None:
        """同步释放全部定时器与观战绑定（注册表移除演员时调用，此时连接已无需通知）。"""
        self._clearTurnTimer()
        self._releaseSpectators()

    async def shutdown(self, operator_login_id: str = "") -> None:
        """优雅停机/强制回收：不等落库成功，尽力广播后清内存（01 §9.3）。"""
        await self.closeMemory(operator_login_id)
