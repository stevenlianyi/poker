"""拱猪出牌校验金用例（07 §5.4 的 9e、9f、9g、9h 与 07 §2.6、§2.10）。

覆盖：有该花色必跟、领对子必跟对、明亮牌在该花色首次出牌时不得领出/跟出
（仅剩一张例外）、缺门可垫、暗亮不受限、一明一暗只限明张。
"""

from __future__ import annotations

import pytest

from game.base import EngineError
from game.families.gongzhu.reveal import REVEAL_BRIGHT, REVEAL_DIM
from game.families.gongzhu.validate import enumerateFollows, enumerateLeads, validatePlay
from tests.game.gongzhuFixture import cards


def _lead(cardList) -> dict:
    return {
        "suit": cardList[0].suit,
        "cards": list(cardList),
        "isPair": len(cardList) == 2,
    }


def _expect(code: str, func, *args, **kwargs) -> None:
    with pytest.raises(EngineError) as info:
        func(*args, **kwargs)
    assert info.value.code == code


# ---------------------------------------------------------------- 9e / 9f / 9g / 9h


def test_case9e_bright_pig_cannot_lead_first_spade() -> None:
    """9e：♠Q 明亮、♠ 首次出牌且手里还有 ♠2 → 不能领出、不能跟出。"""
    hand = cards("SQ#0", "S2#0", "H5#0")
    states = {"SQ#0": REVEAL_BRIGHT}
    _expect("ILLEGAL_PLAY", validatePlay, hand, cards("SQ#0"), None, 2, states, set())
    _expect(
        "ILLEGAL_PLAY",
        validatePlay,
        hand,
        cards("SQ#0"),
        _lead(cards("S3#0")),
        2,
        states,
        set(),
    )


def test_case9f_bright_pig_allowed_when_last_card_of_suit() -> None:
    """9f：手里 ♠ 只剩这张明亮 ♠Q → 可以出（例外条款）。"""
    hand = cards("SQ#0", "H5#0")
    states = {"SQ#0": REVEAL_BRIGHT}
    validatePlay(hand, cards("SQ#0"), None, 2, states, set())
    validatePlay(hand, cards("SQ#0"), _lead(cards("S3#0")), 2, states, set())


def test_case9g_bright_pig_can_be_discarded_when_void() -> None:
    """9g：别人领 ♥，手里无 ♥ 但有明亮 ♠Q → 可以垫（缺门可垫）。"""
    hand = cards("SQ#0", "C5#0")
    states = {"SQ#0": REVEAL_BRIGHT}
    validatePlay(hand, cards("SQ#0"), _lead(cards("H3#0")), 2, states, set())


def test_case9h_bright_and_dim_pig_only_bright_restricted() -> None:
    """9h：一明一暗两张 ♠Q，♠ 首次出牌 → 只能出暗亮那张。"""
    hand = cards("SQ#0", "SQ#1", "H5#0")
    states = {"SQ#0": REVEAL_BRIGHT, "SQ#1": REVEAL_DIM}
    _expect("ILLEGAL_PLAY", validatePlay, hand, cards("SQ#0"), None, 2, states, set())
    validatePlay(hand, cards("SQ#1"), None, 2, states, set())


def test_dim_reveal_has_no_restriction() -> None:
    """暗亮不受任何出牌限制（07 §2.5）。"""
    hand = cards("SQ#0", "S2#0", "H5#0")
    states = {"SQ#0": REVEAL_DIM}
    validatePlay(hand, cards("SQ#0"), None, 2, states, set())


def test_bright_restriction_lifts_after_suit_opened() -> None:
    """该花色已经出过牌后，明亮牌不再受限（限制只作用于首次出牌）。"""
    hand = cards("SQ#0", "S2#0", "H5#0")
    states = {"SQ#0": REVEAL_BRIGHT}
    validatePlay(hand, cards("SQ#0"), None, 2, states, {"S"})


def test_bright_pair_allowed_when_last_pair_of_suit() -> None:
    """两副牌出对子时，该花色只剩这一对 → 例外放行（07 §2.6 第 4 条）。"""
    hand = cards("SQ#0", "SQ#1", "H5#0")
    states = {"SQ#0": REVEAL_BRIGHT, "SQ#1": REVEAL_BRIGHT}
    validatePlay(hand, cards("SQ#0", "SQ#1"), None, 2, states, set())


# ---------------------------------------------------------------- 有牌必跟 / 跟对


def test_must_follow_lead_suit() -> None:
    """有该花色必须跟该花色（07 §2.10「有该花色却垫牌」拒绝）。"""
    hand = cards("S5#0", "H5#0")
    _expect(
        "ILLEGAL_PLAY", validatePlay, hand, cards("H5#0"), _lead(cards("S3#0")), 2, {}, set()
    )


def test_void_can_discard() -> None:
    """缺门可垫任意牌。"""
    hand = cards("H5#0", "C5#0")
    validatePlay(hand, cards("C5#0"), _lead(cards("S3#0")), 2, {}, set())


def test_must_follow_pair_when_pair_available() -> None:
    """领对子时手里有该花色对子必须跟对子（拆对出两单张 → 拒绝）。"""
    hand = cards("S5#0", "S5#1", "S9#0", "H2#0")
    _expect(
        "ILLEGAL_PLAY",
        validatePlay,
        hand,
        cards("S5#0", "S9#0"),
        _lead(cards("SK#0", "SK#1")),
        2,
        {},
        set(),
    )
    validatePlay(hand, cards("S5#0", "S5#1"), _lead(cards("SK#0", "SK#1")), 2, {}, set())


def test_must_play_two_of_suit_when_no_pair() -> None:
    """无对子则出该花色任意 2 张。"""
    hand = cards("S5#0", "S9#0", "H2#0")
    validatePlay(hand, cards("S5#0", "S9#0"), _lead(cards("SK#0", "SK#1")), 2, {}, set())
    _expect(
        "ILLEGAL_PLAY",
        validatePlay,
        hand,
        cards("S5#0", "H2#0"),
        _lead(cards("SK#0", "SK#1")),
        2,
        {},
        set(),
    )


def test_must_include_only_suit_card_when_following_pair() -> None:
    """只剩 1 张该花色时必须带上这一张。"""
    hand = cards("S5#0", "H2#0", "C3#0")
    validatePlay(hand, cards("S5#0", "H2#0"), _lead(cards("SK#0", "SK#1")), 2, {}, set())
    _expect(
        "ILLEGAL_PLAY",
        validatePlay,
        hand,
        cards("H2#0", "C3#0"),
        _lead(cards("SK#0", "SK#1")),
        2,
        {},
        set(),
    )


def test_lead_two_cards_must_be_pair() -> None:
    """领出两张必须是对子（07 §2.10）。"""
    hand = cards("S5#0", "S9#0")
    _expect("ILLEGAL_PLAY", validatePlay, hand, cards("S5#0", "S9#0"), None, 2, {}, set())


def test_one_deck_cannot_lead_pair() -> None:
    """一副牌只能一张一张出。"""
    hand = cards("S5#0", "S9#0", decks=1)
    _expect("ILLEGAL_PLAY", validatePlay, hand, cards("S5#0", "S9#0", decks=1), None, 1, {}, set())


def test_wrong_card_count() -> None:
    """本轮每人出牌张数必须一致。"""
    hand = cards("S5#0", "S9#0")
    _expect("WRONG_CARD_COUNT", validatePlay, hand, cards("S5#0"), _lead(cards("SK#0", "SK#1")), 2, {}, set())
    _expect("WRONG_CARD_COUNT", validatePlay, hand, cards("S5#0", "S9#0"), _lead(cards("SK#0")), 2, {}, set())


def test_first_lead_must_be_club_two() -> None:
    """首局首引必须是 ♣2（07 §2.4）。"""
    hand = cards("C2#0", "S5#0")
    validatePlay(hand, cards("C2#0"), None, 2, {}, set(), mustLeadClub2=True)
    _expect("ILLEGAL_PLAY", validatePlay, hand, cards("S5#0"), None, 2, {}, set(), mustLeadClub2=True)


def test_card_not_in_hand() -> None:
    """出牌必须是本人手牌里的实例 ID。"""
    hand = cards("S5#0")
    _expect("NOT_IN_HAND", validatePlay, hand, cards("S5#1"), None, 2, {}, set())


# ---------------------------------------------------------------- 动作 label 与错误提示（改正 #6）


def test_legal_labels_use_chinese_card_names() -> None:
    """`legal.actions[].label` 必须给中文牌名，不得出现 `C9` / `D4` 这类裸键。"""
    hand = cards("C2#0", "S5#0", "D4#0")
    leads = [option["label"] for option in enumerateLeads(hand, 2, {}, set(), mustLeadClub2=True)]
    assert leads == ["首引 梅花2"]
    assert "出 方片4" in [option["label"] for option in enumerateLeads(hand, 2, {}, set())]

    following = enumerateFollows(hand, _lead(cards("SA#0")), 2, {}, set())
    assert "跟 黑桃5" in [option["label"] for option in following]

    voidHand = cards("D4#0", "H9#0")
    discards = [
        option["label"]
        for option in enumerateFollows(voidHand, _lead(cards("SA#0", "SA#1")), 2, {}, set())
    ]
    assert discards == ["垫 方片4 红桃9"]


def test_error_messages_use_chinese_card_names() -> None:
    """含牌键的错误提示同样走中文（`SQ#0` → 黑桃Q）。"""
    hand = cards("S5#0")
    with pytest.raises(EngineError) as info:
        validatePlay(hand, cards("SQ#1"), None, 2, {}, set())
    assert "黑桃Q" in info.value.message


# ---------------------------------------------------------------- 限制让位（无牌可出时）


def test_bright_restriction_yields_when_no_alternative() -> None:
    """手里该花色全是明亮牌时必须放行，否则玩家无牌可出（工程化兜底，见模块 docstring）。"""
    hand = cards("SQ#0", "SQ#1", "H5#0")
    states = {"SQ#0": REVEAL_BRIGHT, "SQ#1": REVEAL_BRIGHT}
    # 跟 ♠ 单张：两张 ♠ 都受限，没有别的选择 → 放行
    validatePlay(hand, cards("SQ#0"), _lead(cards("S3#0")), 2, states, set())
    # 领出：单张全受限，但可以领 ♥5，因此仍然拒绝
    _expect("ILLEGAL_PLAY", validatePlay, hand, cards("SQ#0"), None, 2, states, set())


def test_bright_restriction_yields_when_only_bright_cards_left() -> None:
    """只剩两张明亮 ♠Q 时，领对子放行（只剩这一对）；领单张仍拒绝（有对子可选）。"""
    hand = cards("SQ#0", "SQ#1")
    states = {"SQ#0": REVEAL_BRIGHT, "SQ#1": REVEAL_BRIGHT}
    validatePlay(hand, cards("SQ#0", "SQ#1"), None, 2, states, set())
    _expect("ILLEGAL_PLAY", validatePlay, hand, cards("SQ#0"), None, 2, states, set())
