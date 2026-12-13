"""掼蛋的跨局状态机：两队级别、升级表、过 A 与三次不过退回 2（07 §3.7、§3.9）。

与升级(双扣) 的差别（07 §4）：掼蛋**没有庄家**，每局打「上局头游所在队伍的级牌」；
升级只给头游方，负方不降级；过 A 看头游队友的名次，而不是「庄家方保庄」。

| 名次组合 | 升级 |
| --- | --- |
| 头游 + 二游（双下） | +3 级 |
| 头游 + 三游 | +2 级 |
| 头游 + 末游 | +1 级 |

过 A（07 §3.7、§3.9）：

- 打 A 时本方头游且队友**不是末游**（1+2 或 1+3）→ 本局获胜，整场结束；
- `pass_ace_requires = "double_down"` 时改为必须 1+2；
- 打 A 但队友末游（1+4）→ 不过 A，下一局继续打 A；**连续三次不过 → 退回 2**（可关）。

全部由 `(上一状态, 本局结果)` 派生：不读时钟、不读环境变量（03 §5.2）。
"""

from __future__ import annotations

__all__ = [
    "LEVEL_MAX",
    "LEVEL_MIN",
    "MATCH_END_PASS_ACE",
    "PROMOTE_BY_PARTNER_RANK",
    "GuandanSession",
    "teamOf",
]

LEVEL_MIN = 2
LEVEL_MAX = 14
MATCH_END_PASS_ACE = "pass_ace"
SEAT_COUNT = 4

# 队友名次 → 升级数（07 §3.7）
PROMOTE_BY_PARTNER_RANK = {2: 3, 3: 2, 4: 1}

PASS_ACE_NOT_LAST = "not_last"
PASS_ACE_DOUBLE_DOWN = "double_down"


def teamOf(seat: int) -> int:
    """固定对家：0/2 一队、1/3 一队（07 §0.2）。"""
    return int(seat) % 2


class GuandanSession:
    """一场（多局）的两队级别与过 A 计数。"""

    def __init__(
        self,
        levelStart: int = LEVEL_MIN,
        seats: int = SEAT_COUNT,
        passAceRequires: str = PASS_ACE_NOT_LAST,
        resetAfterThreeAceFail: bool = True,
        streakBonus: bool = False,
    ):
        self.seat_count = int(seats or SEAT_COUNT)
        start = max(LEVEL_MIN, min(LEVEL_MAX, int(levelStart)))
        self.level_start = start
        self.pass_ace_requires = str(passAceRequires or PASS_ACE_NOT_LAST)
        self.reset_after_three_ace_fail = bool(resetAfterThreeAceFail)
        self.streak_bonus = bool(streakBonus)

        self.levels: list[int] = [start, start]
        self.ace_fail: list[int] = [0, 0]
        self.round_no = 0
        self.rounds: list[dict] = []
        self.passed_ace = False
        self.match_end_reason: str | None = None
        self.last_ranking: list[int] = []
        self.last_win_team: int | None = None
        self.last_outcome: dict | None = None
        self.streak_heads: list[int] = [0, 0]

    # ------------------------------------------------------------ 只读

    def teamOf(self, seat: int) -> int:
        return teamOf(seat)

    def levelOf(self, team: int) -> int:
        return int(self.levels[int(team) % 2])

    def levelOfSeat(self, seat: int) -> int:
        return self.levelOf(self.teamOf(seat))

    def levelInPlay(self) -> int:
        """本局（或下一局）的级牌：上局头游队伍的级别，首局为起始级牌。"""
        if self.last_win_team is None:
            return int(self.level_start)
        return self.levelOf(self.last_win_team)

    def currentLevel(self) -> int:
        return self.levelInPlay()

    def teams(self) -> list[dict]:
        return [{"team_no": team, "level_no": self.levelOf(team)} for team in range(2)]

    @property
    def totals(self) -> list[int]:
        """`pk_game_player.totalScore` 口径：该座所在队伍的当前级别。"""
        return [self.levelOfSeat(seat) for seat in range(self.seat_count)]

    def ranking(self) -> list[dict]:
        """级别高者在前，同级别按座位序。"""
        order = sorted(
            range(self.seat_count),
            key=lambda seat: (-self.levelOfSeat(seat), seat),
        )
        return [
            {"seat": seat, "total": self.levelOfSeat(seat), "rank": index + 1}
            for index, seat in enumerate(order)
        ]

    def winCounts(self) -> list[int]:
        """各座位所在队伍「头游」的次数（`pk_game_player.winCount`）。"""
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
            "level_no": self.levelInPlay(),
            "level_start": self.level_start,
            "ace_fail": list(self.ace_fail),
            "last_ranking": list(self.last_ranking),
            "pass_ace_requires": self.pass_ace_requires,
            "reset_after_three_ace_fail": bool(self.reset_after_three_ace_fail),
        }

    # ------------------------------------------------------------ 推进

    def applyRound(self, outcome: dict) -> dict:
        """把一局结果写进级别与过 A 计数，返回本局的跨局摘要。

        `outcome` 需要：`ranks`（4 个座位按名次）、`head`（头游座位）、
        `partner_rank`（头游队友的名次 2/3/4）、`level_played`（本局级牌）。
        """
        seatCount = self.seat_count
        ranks = [int(seat) % seatCount for seat in (outcome.get("ranks") or [])]
        head = int(outcome.get("head", ranks[0] if ranks else 0)) % seatCount
        partnerRank = int(outcome.get("partner_rank") or 4)
        partnerRank = max(2, min(4, partnerRank))
        levelPlayed = int(outcome.get("level_played") or self.levelInPlay())
        team = self.teamOf(head)

        promote = int(PROMOTE_BY_PARTNER_RANK.get(partnerRank, 1))
        before = list(self.levels)
        failBefore = list(self.ace_fail)
        self.levels[team] = min(LEVEL_MAX, self.levelOf(team) + promote)

        atAce = before[team] >= LEVEL_MAX and levelPlayed >= LEVEL_MAX
        passed = False
        aceReset = False
        failCount = int(self.ace_fail[team])
        if atAce:
            needDouble = self.pass_ace_requires == PASS_ACE_DOUBLE_DOWN
            ok = partnerRank == 2 if needDouble else partnerRank <= 3
            if ok:
                passed = True
                self.passed_ace = True
                self.match_end_reason = MATCH_END_PASS_ACE
            else:
                failCount += 1
                self.ace_fail[team] = failCount
                if self.reset_after_three_ace_fail and failCount >= 3:
                    # 三次打 A 不过 → 退回 2 重打（07 §3.7、§3.9）
                    self.levels[team] = LEVEL_MIN
                    self.ace_fail[team] = 0
                    aceReset = True

        self.round_no += 1
        record = {
            "round_no": self.round_no,
            "head": head,
            "win_team": team,
            "ranks": ranks,
            "partner_rank": partnerRank,
            "promote": promote,
            "level_played": levelPlayed,
            "levels_before": before,
            "levels_after": list(self.levels),
            "ace_fail_before": failBefore,
            "at_ace": bool(atAce),
            "passed_ace": bool(passed),
            "ace_fail_count": int(failCount),
            "ace_reset": bool(aceReset),
        }
        self.rounds.append(record)
        self.last_ranking = list(ranks)
        self.last_win_team = team
        self.last_outcome = record
        return record

    def revertRound(self) -> None:
        """撤销最近一局（结算回滚用；正常路径不会调用）。"""
        if not self.rounds:
            return
        record = self.rounds.pop()
        self.levels = list(record["levels_before"])
        self.ace_fail = list(record.get("ace_fail_before") or [0, 0])
        self.round_no = max(0, self.round_no - 1)
        self.passed_ace = False
        self.match_end_reason = None
        self.last_outcome = self.rounds[-1] if self.rounds else None
        self.last_ranking = list(self.last_outcome["ranks"]) if self.last_outcome else []
        self.last_win_team = self.last_outcome["win_team"] if self.last_outcome else None
