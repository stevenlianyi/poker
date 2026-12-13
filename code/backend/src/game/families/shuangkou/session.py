"""升级(双扣) 的跨局状态机：两队级别、轮庄、过 A（07 §1.3、§1.9、§1.10）。

与拱猪（累积分）最大的差别：升级是**级别制 + 轮庄流动**，跨局状态只有三样——
两队各自的级别、当前庄家、是否已过 A。全部由 `(上一状态, 本局结果)` 派生，
不读时钟、不读环境变量（03 §5.2）。

轮庄（07 §1.3）：

| 本局结果 | 下一局庄家 |
| --- | --- |
| 庄家方胜（闲家未上台） | 庄家的**对家** |
| 闲家上台 | 庄家的**下家** |

过 A（07 §1.9、§1.10）：级别序列 2→3→…→K→A，**打 A 时本方须在 A 上赢一局**才算过 A。
本实现把「在 A 上赢一局」解释为：本局打的级别就是 A（庄家方级别为 A），
且本局庄家方保庄升级（`side == "dealer"`）；此时本场结束。

级别只增不减，且封顶在 A（14）：从 13 连升 3 级也只到 A，下一局仍需在 A 上赢一局。
"""

from __future__ import annotations

from game.families.shuangkou.settle import SIDE_DEALER, STAGE_KEEP, teamOf

__all__ = [
    "LEVEL_MAX",
    "MATCH_END_PASS_ACE",
    "ShuangkouSession",
]

# 级别序列 2…14（14 = A）
LEVEL_MIN = 2
LEVEL_MAX = 14

MATCH_END_PASS_ACE = "pass_ace"


class ShuangkouSession:
    """一场（多局）的两队级别与轮庄。"""

    def __init__(self, levelStart: int = LEVEL_MIN, dealerSeat: int = 0, seats: int = 4,
                 aceMustWin: bool = True):
        self.seat_count = int(seats or 4)
        start = int(levelStart)
        if start < LEVEL_MIN:
            start = LEVEL_MIN
        if start > LEVEL_MAX:
            start = LEVEL_MAX
        self.level_start = start
        self.ace_must_win = bool(aceMustWin)
        self.levels: list[int] = [start, start]
        self.dealer_seat = int(dealerSeat) % self.seat_count
        self.round_no = 0
        self.rounds: list[dict] = []
        self.passed_ace = False
        self.match_end_reason: str | None = None
        self.last_outcome: dict | None = None

    # ------------------------------------------------------------ 只读

    def teamOf(self, seat: int) -> int:
        return teamOf(seat)

    def levelOf(self, team: int) -> int:
        return int(self.levels[int(team) % 2])

    def levelOfSeat(self, seat: int) -> int:
        return self.levelOf(self.teamOf(seat))

    def currentLevel(self) -> int:
        """本局在打的级别 = 庄家方级别（07 §1.9「本局级牌改为庄家方级别」）。"""
        return self.levelOf(self.teamOf(self.dealer_seat))

    def teams(self) -> list[dict]:
        return [
            {"team_no": team, "level_no": self.levelOf(team)}
            for team in range(2)
        ]

    @property
    def totals(self) -> list[int]:
        """`pk_game_player.totalScore` 口径：该座所在队伍的当前级别。"""
        return [self.levelOfSeat(seat) for seat in range(self.seat_count)]

    def ranking(self) -> list[dict]:
        """级别高者在前，同级别按座位序（前端 `match.ranking` 只读这里）。"""
        order = sorted(
            range(self.seat_count),
            key=lambda seat: (-self.levelOfSeat(seat), seat),
        )
        return [
            {"seat": seat, "total": self.levelOfSeat(seat), "rank": index + 1}
            for index, seat in enumerate(order)
        ]

    def winCounts(self) -> list[int]:
        """各座位所在队伍「本局升级」的次数（`pk_game_player.winCount`）。"""
        counts = [0] * self.seat_count
        for record in self.rounds:
            team = int(record.get("win_team") or 0)
            for seat in range(self.seat_count):
                if self.teamOf(seat) == team:
                    counts[seat] += 1
        return counts

    def shouldEnd(self) -> tuple[bool, str | None]:
        return (bool(self.passed_ace), self.match_end_reason)

    def asDict(self) -> dict:
        over, reason = self.shouldEnd()
        return {
            "round_no": self.round_no,
            "totals": list(self.totals),
            "target_score": LEVEL_MAX,
            "round_limit": 0,
            "ranking": self.ranking(),
            "over": over,
            "end_reason": reason,
            "levels": list(self.levels),
            "teams": self.teams(),
            "dealer_seat": self.dealer_seat,
            "level_no": self.currentLevel(),
            "level_start": self.level_start,
        }

    # ------------------------------------------------------------ 推进

    def applyRound(self, outcome: dict) -> dict:
        """把一局结果写进级别与庄家，返回本局的跨局摘要。

        `outcome` 至少包含：`dealer_seat`、`side`（`dealer`/`defender`）、`promote`。
        """
        dealerSeat = int(outcome.get("dealer_seat", self.dealer_seat)) % self.seat_count
        side = str(outcome.get("side") or SIDE_DEALER)
        promote = max(0, int(outcome.get("promote") or 0))
        dealerTeam = self.teamOf(dealerSeat)
        winTeam = dealerTeam if side == SIDE_DEALER else 1 - dealerTeam

        playedLevel = self.levelOf(dealerTeam)
        before = list(self.levels)
        self.levels[winTeam] = min(LEVEL_MAX, self.levelOf(winTeam) + promote)

        passedAce = bool(
            self.ace_must_win
            and side == SIDE_DEALER
            and playedLevel >= LEVEL_MAX
            and winTeam == dealerTeam
        )
        if passedAce:
            self.passed_ace = True
            self.match_end_reason = MATCH_END_PASS_ACE

        if side == SIDE_DEALER:
            nextDealer = (dealerSeat + 2) % self.seat_count  # 庄家的对家
        else:
            nextDealer = (dealerSeat + 1) % self.seat_count  # 庄家的下家

        self.round_no += 1
        record = {
            "round_no": self.round_no,
            "dealer_seat": dealerSeat,
            "dealer_team": dealerTeam,
            "win_team": winTeam,
            "side": side,
            "promote": promote,
            "level_no": playedLevel,
            "levels_before": before,
            "levels_after": list(self.levels),
            "next_dealer_seat": nextDealer,
            "passed_ace": passedAce,
        }
        self.rounds.append(record)
        self.dealer_seat = nextDealer
        self.last_outcome = record
        return record

    def revertRound(self) -> None:
        """撤销最近一局（结算被回滚时用；正常路径不会调用）。"""
        if not self.rounds:
            return
        record = self.rounds.pop()
        self.levels = list(record["levels_before"])
        self.dealer_seat = record["dealer_seat"]
        self.round_no = max(0, self.round_no - 1)
        self.passed_ace = False
        self.match_end_reason = None
        self.last_outcome = self.rounds[-1] if self.rounds else None

    def stageOf(self, side: str) -> str:
        return STAGE_KEEP if side == SIDE_DEALER else "takeover"
