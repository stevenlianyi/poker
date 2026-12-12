"""拱猪 场次累计与结束判定（07 §2.11）。

拱猪是**累积制**，一局不结束比赛：

- 结束条件：任一家 `|累计分| ≥ targetScore`（`0` = 无上限）**或**打满 `roundLimit` 局
  （`0` = 不限），**先到者**结束；
- 累计分跨局保留，只有换场才重置；单局分按 ×1 直接累加（07 §2.11 定稿）；
- 排名按累计分**从低到高**，罚分制下**分最高者输**（`rank=1` 是分最低者）。

本模块只做纯计算，不碰 IO。
"""

from __future__ import annotations

__all__ = ["MATCH_END_ROUND_LIMIT", "MATCH_END_TARGET_SCORE", "MatchSession"]

MATCH_END_TARGET_SCORE = "target_score"
MATCH_END_ROUND_LIMIT = "round_limit"


class MatchSession:
    """一场（多局）的累计分与结束判定。"""

    def __init__(self, targetScore: int = 1000, roundLimit: int = 0, seats: int = 4):
        self.target_score = int(targetScore or 0)
        self.round_limit = int(roundLimit or 0)
        self.seat_count = int(seats or 4)
        self.totals: list[int] = [0] * self.seat_count
        self.round_scores: list[list[int]] = []
        self.round_no = 0

    # ------------------------------------------------------------ 累计

    def addRound(self, deltas) -> dict:
        """记一局：累加并返回 `{round_no, score_delta, totals}`。"""
        values = [int(value) for value in deltas]
        if len(values) != self.seat_count:
            raise ValueError("score_delta 长度必须等于座位数")
        self.round_no += 1
        self.round_scores.append(values)
        for seat, value in enumerate(values):
            self.totals[seat] += value
        return {
            "round_no": self.round_no,
            "score_delta": list(values),
            "totals": list(self.totals),
        }

    # ------------------------------------------------------------ 结束判定

    def targetHit(self) -> bool:
        if self.target_score <= 0:
            return False
        return any(abs(total) >= self.target_score for total in self.totals)

    def limitHit(self) -> bool:
        if self.round_limit <= 0:
            return False
        return self.round_no >= self.round_limit

    def shouldEnd(self) -> tuple[bool, str | None]:
        """`(是否结束, 原因)`：`target_score` 与 `round_limit` 先到者算（07 §2.11）。"""
        if self.targetHit():
            return True, MATCH_END_TARGET_SCORE
        if self.limitHit():
            return True, MATCH_END_ROUND_LIMIT
        return False, None

    # ------------------------------------------------------------ 排名

    def ranking(self) -> list[dict]:
        """按累计分从低到高排名（分最高者输），同分按座位序。"""
        order = sorted(range(self.seat_count), key=lambda seat: (self.totals[seat], seat))
        return [
            {"seat": seat, "total": self.totals[seat], "rank": index + 1}
            for index, seat in enumerate(order)
        ]

    def winnerSeat(self) -> int:
        """本场赢家座位 = 累计分最低者（罚分制）。"""
        return self.ranking()[0]["seat"]

    def loserSeat(self) -> int:
        return self.ranking()[-1]["seat"]

    def winCounts(self) -> list[int]:
        """本场各座位「本局赢家」次数（罚分制取单局分**最低**者，`pk_game_player.winCount`）。"""
        counts = [0] * self.seat_count
        for deltas in self.round_scores:
            best = min(deltas)
            for seat, value in enumerate(deltas):
                if value == best:
                    counts[seat] += 1
        return counts

    def asDict(self) -> dict:
        return {
            "round_no": self.round_no,
            "totals": list(self.totals),
            "target_score": self.target_score,
            "round_limit": self.round_limit,
            "ranking": self.ranking(),
            "over": self.shouldEnd()[0],
            "end_reason": self.shouldEnd()[1],
        }
