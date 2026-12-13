"""掼蛋贡牌 / 还贡 / 抗贡（07 §3.6、§3.9；金用例 15）。"""

from __future__ import annotations

from game.families.guandan.tribute import (
    ANTI_SAME_PLAYER,
    MODE_DOUBLE,
    MODE_SINGLE,
    bigJokerCount,
    planTribute,
    returnCandidates,
    tributeCard,
)
from tests.game.guandanFixture import cards

LEVEL = 10


def _hands(four, one, three, two):
    return [list(four), list(one), list(three), list(two)]


def test_single_down_last_pays_biggest_then_leads() -> None:
    hands = _hands(
        cards("S3#0", "S4#0"),
        cards("S5#0", "S6#0"),
        cards("S7#0", "S8#0"),
        cards("S9#0", "SK#0"),  # 末游手里最大是 K
    )
    plan = planTribute(hands, [0, 1, 2, 3], LEVEL)
    assert plan.mode == MODE_SINGLE and plan.resisted is False
    assert len(plan.pairs) == 1
    pair = plan.pairs[0]
    assert (pair["from_seat"], pair["to_seat"]) == (3, 0)
    assert pair["card"].key == "SK"
    assert plan.first_lead == 3  # 末游先出
    assert plan.payers == (3,) and plan.receivers == (0,)


def test_tribute_card_excludes_hearts_level_card() -> None:
    hand = cards("H10#0", "S9#0", "S2#0")
    assert tributeCard(hand, LEVEL).key == "S9"


def test_double_down_bigger_card_goes_to_head() -> None:
    hands = _hands(
        cards("S3#0"),
        cards("SK#0", "S4#0"),  # 三游：最大 K
        cards("S5#0"),
        cards("SA#0", "S6#0"),  # 末游：最大 A
    )
    plan = planTribute(hands, [0, 2, 1, 3], LEVEL)
    assert plan.mode == MODE_DOUBLE and plan.resisted is False
    mapping = {item["from_seat"]: item for item in plan.pairs}
    assert mapping[3]["to_seat"] == 0 and mapping[3]["big"] is True
    assert mapping[3]["card"].key == "SA"
    assert mapping[1]["to_seat"] == 2 and mapping[1]["big"] is False
    assert mapping[1]["card"].key == "SK"
    assert plan.first_lead == 3  # 贡大牌者先出


def test_equal_tribute_cards_lead_by_head_next_seat() -> None:
    hands = _hands(
        cards("S3#0"),
        cards("SA#0", "S4#0"),
        cards("S5#0"),
        cards("SA#1", "S6#0"),
    )
    plan = planTribute(hands, [0, 2, 1, 3], LEVEL)
    mapping = {item["from_seat"]: item for item in plan.pairs}
    # 顺时针（座位号递减）从 0 出发先遇到 3 → 头游拿 3 号的牌
    assert mapping[3]["to_seat"] == 0
    assert mapping[1]["to_seat"] == 2
    assert plan.first_lead == 1  # 上游（头游 0）的下家


def test_golden_15_two_big_jokers_total_resists() -> None:
    hands = _hands(
        cards("S3#0"),
        cards("JOKER_BIG#0", "S4#0"),
        cards("S5#0"),
        cards("JOKER_BIG#1", "S6#0"),
    )
    plan = planTribute(hands, [0, 2, 1, 3], LEVEL)
    assert plan.resisted is True and plan.pairs == ()
    assert plan.first_lead == 0  # 抗贡：头游先出
    assert plan.reason == "two_big_jokers"


def test_single_down_two_big_jokers_resists() -> None:
    hands = _hands(
        cards("S3#0"),
        cards("S4#0"),
        cards("S5#0"),
        cards("JOKER_BIG#0", "JOKER_BIG#1"),
    )
    plan = planTribute(hands, [0, 1, 2, 3], LEVEL)
    assert plan.resisted is True and plan.first_lead == 0


def test_strict_mode_needs_same_player_two_big_jokers() -> None:
    hands = _hands(
        cards("S3#0"),
        cards("JOKER_BIG#0", "S4#0"),
        cards("S5#0"),
        cards("JOKER_BIG#1", "S6#0"),
    )
    assert bigJokerCount(hands[1]) == 1
    plan = planTribute(hands, [0, 2, 1, 3], LEVEL, antiMode=ANTI_SAME_PLAYER)
    assert plan.resisted is False


def test_return_candidates_only_under_ten() -> None:
    hand = cards("S3#0", "H10#0", "SJ#0", "SQ#0", "SK#0", "SA#0", "S2#0", "JOKER_BIG#0")
    allowed = {card.key for card in returnCandidates(hand, LEVEL)}
    assert allowed == {"S3", "H10"}  # 级牌 10 允许（07 §3.6 待确认项取「允许」）
    strict = {card.key for card in returnCandidates(hand, LEVEL, restriction="no_level_card")}
    assert strict == {"S3"}


def test_return_candidates_empty_when_no_small_card() -> None:
    hand = cards("SJ#0", "SQ#0", "SK#0", "SA#0", "S2#0")
    assert returnCandidates(hand, LEVEL) == []
