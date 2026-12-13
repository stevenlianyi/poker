"""升级(双扣) 抓分、抠底与升级（07 §1.7–§1.9；07 §5.4 用例 16–22、26、27）。

抠底只认「闲家赢末轮」，`底分 × 张数 × 2`（1 张 ×2、2 张 ×4、3 张 ×6…）；
升级表按 `T` 与 `40N` 判定。
"""

from __future__ import annotations

import pytest

from game.families.shuangkou.settle import (
    SQUEEZE_FACTOR,
    dealerSide,
    promotion,
    settleRound,
    squeezeScore,
    teamOf,
    trickPoints,
)
from tests.game.shuangkouFixture import cards


# ---------------------------------------------------------------- 阵营与抓分


def test_team_is_fixed_partner_pairing():
    assert [teamOf(seat) for seat in range(4)] == [0, 1, 0, 1]
    assert dealerSide(2) == 0
    assert dealerSide(3) == 1


def test_trick_points_counts_five_ten_and_king():
    """只有 5 / 10 / K 有分：5 分、10 分、10 分（07 §1.7）。"""
    assert trickPoints(cards("S5#0", "H10#0", "CK#0")) == 25
    assert trickPoints(cards("SA#0", "D3#0", "S2#0")) == 0


# ---------------------------------------------------------------- 抠底


def test_squeeze_hundred_when_five_card_throw():
    """用例 16：底分 10，末手 5 张甩牌，闲家赢 → 抠底 100（10 × 5 × 2）。"""
    result = squeezeScore(10, 5, lastWinnerSeat=1, dealerSeat=0)
    assert result["triggered"] is True
    assert result["score"] == 100
    assert result["count"] == 5
    assert result["multiplier"] == 10


def test_squeeze_single_card():
    """用例 17：底分 10，末手单张，闲家赢 → 抠底 20（10 × 1 × 2）。"""
    result = squeezeScore(10, 1, lastWinnerSeat=3, dealerSeat=0)
    assert result["triggered"] is True
    assert result["score"] == 20
    assert result["multiplier"] == 2


def test_squeeze_four_card_tractor():
    """用例 19：底分 15，末手 4 张拖拉机，闲家赢 → 抠底 120（15 × 4 × 2）。"""
    result = squeezeScore(15, 4, lastWinnerSeat=1, dealerSeat=0)
    assert result["score"] == 120
    assert result["multiplier"] == 8


def test_squeeze_multiplier_is_card_count_times_two():
    """倍率 = 张数 × 2：1→2、2→4、3→6、4→8、5→10（07 §1.8）。"""
    assert SQUEEZE_FACTOR == 2
    for count in range(1, 9):
        result = squeezeScore(10, count, lastWinnerSeat=1, dealerSeat=0)
        assert result["multiplier"] == count * 2
        assert result["score"] == 10 * count * 2


def test_squeeze_not_triggered_when_dealer_side_wins():
    """用例 18 / 27：末轮庄家（含对家）赢 → 保底，闲家 +0。"""
    for winner in (0, 2):
        result = squeezeScore(20, 3, lastWinnerSeat=winner, dealerSeat=0)
        assert result["triggered"] is False
        assert result["score"] == 0
        assert result["reason"] == "dealer_kept_bottom"


def test_squeeze_ignores_zero_or_negative_inputs():
    assert squeezeScore(0, 5, lastWinnerSeat=1, dealerSeat=0)["score"] == 0
    assert squeezeScore(10, -1, lastWinnerSeat=1, dealerSeat=0)["score"] == 0


# ---------------------------------------------------------------- 升级表


@pytest.mark.parametrize(
    ("total", "side", "promote"),
    [
        (0, "dealer", 3),
        (39, "dealer", 2),
        (40, "dealer", 1),
        (79, "dealer", 1),
        (80, "defender", 0),
        (119, "defender", 0),
        (120, "defender", 1),
        (160, "defender", 2),
    ],
)
def test_promotion_two_decks(total, side, promote):
    """用例 21 / 22 与 40N 边界：2 副时 N=2，上台线 80。"""
    result = promotion(total, 2)
    assert result["side"] == side
    assert result["promote"] == promote
    assert result["threshold"] == 80


def test_promotion_scales_with_decks():
    """3 副 N=3：上台线 120，T=120 仅上台不升级。"""
    assert promotion(119, 3) == {
        "side": "dealer",
        "promote": 1,
        "stage": "keep",
        "threshold": 120,
    }
    assert promotion(120, 3)["side"] == "defender"
    assert promotion(120, 3)["promote"] == 0
    assert promotion(240, 3)["promote"] == 3


# ---------------------------------------------------------------- 一局结算


def test_settle_round_takes_over_and_promotes_two():
    """用例 20：2 副、底分 10、末手 5 张、闲家抓 70 → 抠底 100，T=170，上台并升 2 级。"""
    result = settleRound(
        decks=2,
        dealerSeat=0,
        defenderPoints=70,
        bottomScore=10,
        lastLeadCount=5,
        lastWinnerSeat=1,
    )
    assert result["defender_points"] == 70
    assert result["squeeze"]["score"] == 100
    assert result["total"] == 170
    assert result["side"] == "defender"
    assert result["promote"] == 2
    assert result["stage"] == "takeover"
    assert result["dealer_team"] == 0
    assert result["last_lead_count"] == 5


def test_settle_round_dealer_keeps_when_bottom_saved():
    """用例 27：末轮庄家对家赢 → 抠底 0，T 只有牌面分。"""
    result = settleRound(
        decks=2,
        dealerSeat=0,
        defenderPoints=30,
        bottomScore=10,
        lastLeadCount=2,
        lastWinnerSeat=2,
    )
    assert result["squeeze"]["triggered"] is False
    assert result["total"] == 30
    assert result["side"] == "dealer"
    assert result["promote"] == 2
    assert result["stage"] == "keep"


def test_settle_round_zero_points_promotes_three():
    """用例 22：闲家 T=0 → 庄家方 +3 级。"""
    result = settleRound(
        decks=2,
        dealerSeat=2,
        defenderPoints=0,
        bottomScore=15,
        lastLeadCount=4,
        lastWinnerSeat=2,
    )
    assert result["total"] == 0
    assert result["side"] == "dealer"
    assert result["promote"] == 3
