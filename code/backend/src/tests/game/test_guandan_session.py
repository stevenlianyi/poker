"""掼蛋升级与过 A（07 §3.7、§3.9；金用例 14）。"""

from __future__ import annotations

from game.families.guandan.session import MATCH_END_PASS_ACE, GuandanSession, teamOf


def _round(session: GuandanSession, ranks, partnerRank: int, level: int | None = None) -> dict:
    return session.applyRound(
        {
            "ranks": ranks,
            "head": ranks[0],
            "partner_rank": partnerRank,
            "level_played": session.levelInPlay() if level is None else level,
        }
    )


def test_fixed_teams() -> None:
    assert [teamOf(seat) for seat in range(4)] == [0, 1, 0, 1]


def test_promotion_table() -> None:
    double = GuandanSession(levelStart=2)
    assert _round(double, [0, 2, 1, 3], 2)["promote"] == 3
    assert double.levels == [5, 2]

    oneThree = GuandanSession(levelStart=2)
    assert _round(oneThree, [0, 1, 2, 3], 3)["promote"] == 2
    assert oneThree.levels == [4, 2]

    oneFour = GuandanSession(levelStart=2)
    assert _round(oneFour, [0, 1, 3, 2], 4)["promote"] == 1
    assert oneFour.levels == [3, 2]


def test_level_in_play_follows_last_winning_team() -> None:
    session = GuandanSession(levelStart=2)
    assert session.levelInPlay() == 2
    _round(session, [1, 3, 0, 2], 2)  # 1/3 一队双下 → 该队 +3
    assert session.levels == [2, 5]
    assert session.levelInPlay() == 5  # 下一局打上局头游队伍的级牌


def test_golden_14_ace_with_partner_last_does_not_pass() -> None:
    session = GuandanSession(levelStart=14)
    record = _round(session, [0, 1, 3, 2], 4)  # 1+4：队友末游
    assert record["passed_ace"] is False
    assert record["at_ace"] is True
    assert session.passed_ace is False
    assert session.levels[0] == 14  # 继续打 A
    assert session.ace_fail[0] == 1


def test_ace_passes_with_one_three() -> None:
    session = GuandanSession(levelStart=14)
    record = _round(session, [0, 1, 2, 3], 3)  # 1+3 即可过
    assert record["passed_ace"] is True
    assert session.passed_ace is True
    assert session.match_end_reason == MATCH_END_PASS_ACE


def test_ace_double_down_requirement() -> None:
    session = GuandanSession(levelStart=14, passAceRequires="double_down")
    assert _round(session, [0, 1, 2, 3], 3)["passed_ace"] is False
    # 退回 2 之前先看第二次：仍是 1+3，不过
    assert _round(session, [0, 1, 2, 3], 3)["passed_ace"] is False
    assert session.levels[0] == 14


def test_three_ace_failures_reset_to_two() -> None:
    session = GuandanSession(levelStart=14)
    records = [_round(session, [0, 1, 3, 2], 4) for _ in range(3)]
    assert [item["ace_fail_count"] for item in records] == [1, 2, 3]
    assert records[-1]["ace_reset"] is True
    assert session.levels[0] == 2
    assert session.levelInPlay() == 2


def test_three_ace_failures_keep_ace_when_switch_off() -> None:
    session = GuandanSession(levelStart=14, resetAfterThreeAceFail=False)
    for _ in range(3):
        record = _round(session, [0, 1, 3, 2], 4)
    assert record["ace_reset"] is False
    assert session.levels[0] == 14
    assert session.ace_fail[0] == 3


def test_totals_and_ranking_use_team_level() -> None:
    session = GuandanSession(levelStart=2)
    _round(session, [0, 2, 1, 3], 2)
    assert session.totals == [5, 2, 5, 2]
    ranking = session.ranking()
    assert [item["seat"] for item in ranking] == [0, 2, 1, 3]
    assert session.winCounts() == [1, 0, 1, 0]
