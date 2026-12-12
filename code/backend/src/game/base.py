"""引擎契约（03 §5.1–§5.3）：纯函数、无 IO、无时钟、无环境变量。

三层约定：
  1. **纯函数**：`apply()` 只改内存态并返回事件列表，不触库、不写文件、不读环境变量
     （03 §5.2）。落库、补 `seq`/`ts`、广播由 `realtime` 层负责（03 §5.5）。
  2. **确定性**：同一 `(snapshot, seed, actions)` 必得同一 `(state, events, settlement)`；
     随机只来自 `seed`（07 §0.3）。
  3. **隐私**：`public_state(viewer_seat)` 是唯一对外出口，手牌明文只给本人；
     拱猪的暗亮牌不得泄露牌面（07 §2.5.1）。

事件形状（03 §5.5）：引擎产出**纯数据**，`seq`/`ts` 由调用方补：

    {"type": "event.played", "data": {...}, "seat": 2, "action": "play", "cards": ["S7#0"]}
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

__all__ = [
    "PHASE_DEAL",
    "PHASE_INIT",
    "PHASE_MATCH_END",
    "PHASE_NEXT_ROUND",
    "PHASE_PLAY",
    "PHASE_REVEAL",
    "PHASE_SETTLE",
    "SUB_FOLLOW",
    "SUB_LEAD",
    "EngineContext",
    "EngineError",
    "RuleEngine",
    "makeEvent",
]

# 对局状态机（07 §5.1）
PHASE_INIT = "INIT"
PHASE_DEAL = "DEAL"
PHASE_REVEAL = "REVEAL"
PHASE_PLAY = "PLAY"
PHASE_SETTLE = "SETTLE"
PHASE_NEXT_ROUND = "NEXT_ROUND"
PHASE_MATCH_END = "MATCH_END"

# PLAY 内部子状态（07 §5.1）
SUB_LEAD = "lead"
SUB_FOLLOW = "follow"

# 对外展示的阶段名（04 §9.5 event.phase_changed 的小写取值）
PHASE_VIEW = {
    PHASE_INIT: "waiting",
    PHASE_DEAL: "dealing",
    PHASE_REVEAL: "reveal",
    PHASE_PLAY: "play",
    PHASE_SETTLE: "settled",
    PHASE_NEXT_ROUND: "dealing",
    PHASE_MATCH_END: "finished",
}


class EngineError(Exception):
    """引擎拒绝动作（04 §10.2 的冻结错误码）。

    引擎不 import `common.bizCommon`：`game/` 目录必须与配置、数据库、日志解耦
    （03 §5.2），因此这里自带一个只有 `code`/`message` 的异常，由 `realtime` 层
    翻译成 WS `error`。
    """

    def __init__(self, code: str, message: str = ""):
        self.code = str(code or "BAD_ACTION")
        self.message = str(message or "")
        super().__init__(f"{self.code}: {self.message}")


@dataclass(frozen=True)
class EngineContext:
    """`RoundContext`（03 §5.3）：由 `realtime` 组装，引擎只读。"""

    rule_snapshot: dict
    game_id: int = 0
    round_no: int = 1
    seed: int = 0
    seats: tuple = ()
    dealer_seat: int = 0
    turn_timeout: dict = field(default_factory=lambda: {"enabled": False, "seconds": 0})

    @property
    def params(self) -> dict:
        return dict((self.rule_snapshot or {}).get("params") or {})

    @property
    def family_code(self) -> str:
        return str((self.rule_snapshot or {}).get("ruleFamilyCode") or "")

    @property
    def snapshot_version(self) -> int:
        return int((self.rule_snapshot or {}).get("snapshotVersion") or 1)


def makeEvent(eventType: str, data: dict | None = None, seat: int | None = None,
              action: str = "", cards=()) -> dict:
    """拼一条引擎事件（纯数据）：`seq`/`ts` 由 `realtime` 补（03 §5.5）。"""
    return {
        "type": str(eventType),
        "data": dict(data or {}),
        "seat": seat,
        "action": str(action or ""),
        "cards": list(cards or ()),
    }


class RuleEngine(ABC):
    """玩法引擎契约（03 §5.3）。子类必须保持纯函数语义。"""

    family_code: str = ""

    # ------------------------------------------------------------ 构造

    @classmethod
    @abstractmethod
    def from_snapshot(cls, ctx: EngineContext) -> "RuleEngine":
        """按冻结快照 + 种子建引擎（回放与实盘走同一条路径）。"""

    # ------------------------------------------------------------ 推进

    @abstractmethod
    def start(self) -> list[dict]:
        """开局：`INIT → DEAL → REVEAL`，返回事件列表。"""

    @abstractmethod
    def apply(self, seat: int, action: dict) -> list[dict]:
        """执行一个动作并返回事件列表；非法动作抛 `EngineError`。"""

    @abstractmethod
    def legal_actions(self, seat: int) -> dict:
        """该座位当前合法动作（04 §9.6 `legal`）：服务端判定结果，前端只展示。"""

    # ------------------------------------------------------------ 视图

    @abstractmethod
    def public_state(self, viewer_seat: int | None) -> dict:
        """对外快照片段：手牌只给 `viewer_seat`，暗亮只给张数（07 §2.5.1）。"""

    @abstractmethod
    def is_finished(self) -> bool:
        """本场是否已结束（`|累计| ≥ targetScore` 或打满 `roundLimit`）。"""

    # ------------------------------------------------------------ 结算

    @abstractmethod
    def settlement(self) -> dict | None:
        """最近一局的 `RoundSettlement`（03 §5.3），供 `persist.save_round` 落库。"""
