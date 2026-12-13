"""升级(双扣) 跨局状态机（07 §1.3、§1.9、§1.10）。

跨局状态只有三样：两队级别、当前庄家、是否已过 A；全部由 `(上一状态, 本局结果)` 派生。
"""

from __future__ import annotations

from game.families.shuangkou.session import (
    LEVEL_MAX,
    MATCH_END_PASS_ACE,
    ShuangkouSession,
)


def _outcome(dealerSeat: int, side: str, promote: int) -> dict:
    return {"dealer_seat": dealerSeat, "side": side, "promote": promote}


# ---------------------------------------------------------------- 初始状态


def test_new_session_starts_with_both_teams_at_start_level():
    session = ShuangkouSession(levelStart=2, dealerSeat=0)
    assert session.levels == [2, 2]
    assert session.currentLevel() == 2
    assert session.dealer_seat == 0
    assert session.shouldEnd() == (False, None)


def test_level_start_is_clamped_to_range():
    assert ShuangkouSession(levelStart=1).level_start == 2
    assert ShuangkouSession(levelStart=99).level_start == LEVEL_MAX


def test_totals_and_ranking_follow_team_level():
    session = ShuangkouSession(levelStart=5, dealerSeat=0)
    assert session.totals == [5, 5, 5, 5]
    session.applyRound(_outcome(0, "dealer", 2))
    # 0/2 队升到 7，1/3 队仍是 5
    assert session.totals == [7, 5, 7, 5]
    ranking = session.ranking()
    assert [item["seat"] for item in ranking[:2]] == [0, 2]
    assert ranking[0]["total"] == 7
    assert ranking[3]["rank"] == 4


# ---------------------------------------------------------------- 轮庄


def test_dealer_win_passes_deal_to_partner():
    """庄家方胜 → 下一局庄家是庄家的对家（07 §1.3）。"""
    session = ShuangkouSession(levelStart=2, dealerSeat=1)
    record = session.applyRound(_outcome(1, "dealer", 1))
    assert record["next_dealer_seat"] == 3
    assert session.dealer_seat == 3
    assert session.levels == [2, 3]


def test_takeover_passes_deal_to_next_seat():
    """闲家上台 → 下一局庄家是庄家的下家（07 §1.3）。"""
    session = ShuangkouSession(levelStart=2, dealerSeat=1)
    record = session.applyRound(_outcome(1, "defender", 1))
    assert record["next_dealer_seat"] == 2
    assert session.dealer_seat == 2
    assert session.levels == [3, 2]


def test_levels_only_rise_and_cap_at_ace():
    """级别只增不减、封顶 A（14）：13 连升 3 级只到 A。"""
    session = ShuangkouSession(levelStart=13, dealerSeat=0)
    session.applyRound(_outcome(0, "dealer", 3))
    assert session.levels[0] == LEVEL_MAX
    assert session.shouldEnd() == (False, None)


def test_round_records_keep_level_history():
    session = ShuangkouSession(levelStart=2, dealerSeat=0)
    first = session.applyRound(_outcome(0, "dealer", 2))
    second = session.applyRound(_outcome(2, "defender", 1))
    assert first["levels_before"] == [2, 2]
    assert first["levels_after"] == [4, 2]
    assert second["dealer_seat"] == 2
    assert second["levels_after"] == [4, 3]
    assert session.round_no == 2
    assert session.winCounts() == [1, 1, 1, 1]


# ---------------------------------------------------------------- 过 A


def test_winning_on_ace_ends_match():
    """打 A 时庄家方保庄升级 → 过 A，本场结束（07 §1.9、§1.10）。"""
    session = ShuangkouSession(levelStart=LEVEL_MAX, dealerSeat=0)
    assert session.currentLevel() == LEVEL_MAX
    record = session.applyRound(_outcome(0, "dealer", 1))
    assert record["passed_ace"] is True
    assert session.shouldEnd() == (True, MATCH_END_PASS_ACE)
    assert session.asDict()["over"] is True


def test_losing_on_ace_does_not_end_match():
    session = ShuangkouSession(levelStart=LEVEL_MAX, dealerSeat=0)
    record = session.applyRound(_outcome(0, "defender", 1))
    assert record["passed_ace"] is False
    assert session.shouldEnd() == (False, None)


def test_pass_ace_can_be_disabled():
    session = ShuangkouSession(levelStart=LEVEL_MAX, dealerSeat=0, aceMustWin=False)
    record = session.applyRound(_outcome(0, "dealer", 1))
    assert record["passed_ace"] is False
    assert session.shouldEnd() == (False, None)


def test_revert_round_restores_previous_state():
    session = ShuangkouSession(levelStart=2, dealerSeat=0)
    session.applyRound(_outcome(0, "dealer", 2))
    session.applyRound(_outcome(2, "defender", 1))
    session.revertRound()
    assert session.levels == [4, 2]
    assert session.dealer_seat == 2
    assert session.round_no == 1
    session.revertRound()
    assert session.levels == [2, 2]
    assert session.dealer_seat == 0
    assert session.round_no == 0
    session.revertRound()  # 空栈不再变
    assert session.round_no == 0
