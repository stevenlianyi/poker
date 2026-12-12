"""拱猪场次参数与结束判定（07 §2.11；03 §2.5 的参数口径）。

`targetScore`：任一家 `|累计分| ≥ targetScore` 立即结束（`0` = 无上限）。
`roundLimit`：打满 N 局结束（`0` = 不限）；两者**先到者**结束。
排名按累计分从低到高，罚分制下分最高者输。
"""

from __future__ import annotations

from game.families.gongzhu.session import MatchSession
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


def test_ranking_lowest_score_is_rank_one() -> None:
    """罚分制：分最低者 rank 1，分最高者输。"""
    session = MatchSession(targetScore=0, roundLimit=0)
    session.addRound([-300, 100, -200, 0])
    ranking = session.ranking()
    assert [item["seat"] for item in ranking] == [0, 2, 3, 1]
    assert [item["rank"] for item in ranking] == [1, 2, 3, 4]
    assert session.winnerSeat() == 0
    assert session.loserSeat() == 1


def test_ranking_tie_breaks_by_seat() -> None:
    session = MatchSession(targetScore=0, roundLimit=0)
    session.addRound([-100, -100, -100, -100])
    assert [item["seat"] for item in session.ranking()] == [0, 1, 2, 3]


def test_win_counts_count_round_winner_lowest_score() -> None:
    """`winCount` = 本局赢家次数；罚分制下赢家是单局分**最低**者（07 §2.11）。"""
    session = MatchSession(targetScore=0, roundLimit=0)
    session.addRound([-100, -50, -200, 0])
    session.addRound([-300, -50, 0, -50])
    assert session.winCounts() == [1, 0, 1, 0]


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
