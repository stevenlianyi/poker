"""拱猪场次参数与结束判定（07 §2.11；03 §2.5 的参数口径）。

`targetScore`：任一家 `|累计分| ≥ targetScore` 立即结束（`0` = 无上限）。
`roundLimit`：打满 N 局结束（`0` = 不限）；两者**先到者**结束。
排名按累计分从高到低（分高者优）；单局赢家 = 本局分最高且为正者，无人正分则该局无赢家。
"""

from __future__ import annotations

from game.families.gongzhu.session import MatchSession, roundWinnerSeat
from tests.game.gongzhuFixture import engineOf


def test_target_score_hit_ends_match() -> None:
    """`targetScore=1000` 命中即结束。"""
    session = MatchSession(targetScore=1000, roundLimit=0)
    session.addRound([-400, -300, -200, -100])
    assert session.shouldEnd() == (False, None)
    session.addRound([-600, 0, 0, 0])
    assert session.totals == [-1000, -300, -200, -100]
    assert session.shouldEnd() == (True, "target_score")


def test_target_score_hits_on_positive_side_too() -> None:
    """满贯翻正同样触发 `|累计| ≥ targetScore`。"""
    session = MatchSession(targetScore=300, roundLimit=0)
    session.addRound([400, -100, -100, -200])
    assert session.shouldEnd() == (True, "target_score")


def test_target_score_zero_means_no_limit() -> None:
    session = MatchSession(targetScore=0, roundLimit=0)
    for _ in range(50):
        session.addRound([-5000, 0, 0, 0])
    assert session.shouldEnd() == (False, None)


def test_round_limit_ends_match() -> None:
    """`roundLimit=4` 打满 4 局结束。"""
    session = MatchSession(targetScore=0, roundLimit=4)
    for _ in range(3):
        session.addRound([-10, -10, -10, -10])
    assert session.shouldEnd() == (False, None)
    session.addRound([-10, -10, -10, -10])
    assert session.shouldEnd() == (True, "round_limit")


def test_target_score_wins_over_round_limit_when_both_hit() -> None:
    """先到者结束：同一局同时命中时按 `target_score` 归因（07 §2.11）。"""
    session = MatchSession(targetScore=100, roundLimit=1)
    session.addRound([-100, 0, 0, 0])
    assert session.shouldEnd() == (True, "target_score")


def test_ranking_highest_score_is_rank_one() -> None:
    """分高者优：累计分最高者 rank 1，累计分最低者末位（07 §2.11）。"""
    session = MatchSession(targetScore=0, roundLimit=0)
    session.addRound([-300, 100, -200, 0])
    ranking = session.ranking()
    assert [item["seat"] for item in ranking] == [1, 3, 2, 0]
    assert [item["rank"] for item in ranking] == [1, 2, 3, 4]
    assert session.winnerSeat() == 1
    assert session.loserSeat() == 0


def test_ranking_tie_breaks_by_seat() -> None:
    session = MatchSession(targetScore=0, roundLimit=0)
    session.addRound([-100, -100, -100, -100])
    assert [item["seat"] for item in session.ranking()] == [0, 1, 2, 3]


def test_round_winner_is_positive_highest_score() -> None:
    """金用例：`deltas = [-400, 0, +20, -120]` 时本局赢家是 +20 的座位，不是最低分座位。"""
    assert roundWinnerSeat([-400, 0, 20, -120]) == 2
    assert roundWinnerSeat([-400, -100, -200, -120]) == 1  # 无人正分：回填最高分座位
    assert roundWinnerSeat([10, 10, -20, -30]) == 0  # 并列正分：取座位序靠前者


def test_win_counts_count_only_positive_round_winner() -> None:
    """`winCount` 只在本局分最高且为正时累加（07 §2.11）。"""
    session = MatchSession(targetScore=0, roundLimit=0)
    session.addRound([-100, -50, -200, 20])  # 座位 3 唯一正分
    session.addRound([10, 10, -300, -50])  # 座位 0/1 并列最高正分，并列计
    session.addRound([-100, 0, -200, -50])  # 无人正分：本局无赢家
    assert session.winCounts() == [1, 1, 0, 1]


def test_target_score_hit_keeps_ranking_by_points() -> None:
    """越界只结束本场，不改变名次口径（07 §2.11 拍板：不额外置底）。"""
    session = MatchSession(targetScore=300, roundLimit=0)
    session.addRound([400, -100, -100, -200])
    assert session.shouldEnd() == (True, "target_score")
    assert [item["seat"] for item in session.ranking()] == [0, 1, 2, 3]


def test_engine_params_drive_match_end() -> None:
    """引擎按快照参数收场：`round_limit=1` 打完一局即结束。"""
    engine = engineOf(seed=99, round_limit=1)
    engine.start()
    _playUntilSettled(engine)
    assert engine.is_finished() is True
    assert engine.settlement()["match_end_reason"] == "round_limit"


def test_engine_continues_when_no_limit_hit() -> None:
    engine = engineOf(seed=99, round_limit=0, target_score=1000)
    engine.start()
    _playUntilSettled(engine)
    assert engine.is_finished() is False
    assert engine.settlement()["match_over"] is False
    engine.nextRound()
    assert engine.to_state()["round"]["round_no"] == 2


def _playUntilSettled(engine) -> None:
    guard = 0
    while engine.settlement() is None:
        seat = engine.currentTurn()
        plays = [item for item in engine.legal_actions(seat)["actions"] if item["action"] == "play"]
        assert plays, f"座位 {seat} 没有合法出牌"
        engine.apply(seat, {"action": "play", "cards": plays[0]["cards"]})
        guard += 1
        assert guard < 1000, "一局不应该超过 4×26 步"
