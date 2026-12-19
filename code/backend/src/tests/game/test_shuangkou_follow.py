"""升级(双扣) 跟牌 / 毙牌 / 甩牌校验（07 §1.6；07 §5.4 用例 2、3、4、34、35）。

- 有牌必跟、对子必跟对、拖拉机按总张数对齐；
- 毙牌：全主牌 + 张数不少于领出 + **对子数不少于领出**，才能赢墩；
- 完全缺门时结构不足的全主牌不算毙牌，按垫牌处理（合法、视为最小、不能赢）——
  缺门且只有主牌时可垫两张主牌或「一张主牌 + 一张副牌」（Steven 2026-12-15 定稿）；
- 完全缺门时任意同张数组合都合法：枚举另给「任选 N 张」动作，前端放开整手牌；
- 无主局主牌 = 王 + 级牌，级牌对与王对都能毙副牌（同一套判定的自然结果）；
- 甩牌被管住按 strict 强制改出最小一组合法牌。
"""

from __future__ import annotations

import pytest

from game.base import EngineError
from game.families.shuangkou.engine import PHASE_PLAY
from game.families.shuangkou.follow import (
    enumerateFollows,
    enumerateLeads,
    leadOf,
    validateFollow,
    validateLead,
)
from game.families.shuangkou.patterns import patternOf
from game.families.shuangkou.trick import beats
from tests.game.shuangkouFixture import cards, engineOf, trumpOf


def _lead(cardList, trump) -> dict:
    return leadOf(cardList, trump)


def _ids(cardList) -> list[str]:
    return sorted(card.id for card in cardList)


# ---------------------------------------------------------------- 毙牌


def test_ruff_with_two_pairs_is_legal():
    """打 10、主 ♠：副牌 2 对，用主牌 2 对毙 → 合法（07 §5.4 用例 2）。"""
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1", "H7#0", "H7#1"), trump)
    hand = cards("S2#0", "S2#1", "S3#0", "S3#1", "SA#0")
    validateFollow(hand, cards("S2#0", "S2#1", "S3#0", "S3#1"), lead, trump)


def test_void_trumps_without_pairs_are_legal_discards():
    """完全缺门、结构不足的全主牌按垫牌处理：合法但不能赢（07 §5.4 用例 3 修订）。

    Steven 2026-12-15 定稿：领 2 对方片、手里只有 4 张互不成对的主牌时，
    允许垫这 4 张主牌（视为最小），不再以「毙牌结构不足」拒绝。
    """
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1", "H7#0", "H7#1"), trump)
    hand = cards("S2#0", "S3#0", "S4#0", "S5#0")
    played = cards("S2#0", "S3#0", "S4#0", "S5#0")
    validateFollow(hand, played, lead, trump)
    assert beats(
        {"cards": played, "pattern": patternOf(played, trump)},
        {"cards": lead["cards"], "pattern": lead["pattern"]},
        lead,
        trump,
    ) is False


def test_void_only_trumps_can_discard_two_trumps():
    """打 2 主红桃：缺方片且手里全是主牌，垫两张主牌（含红桃 Q）合法且不能赢。"""
    trump = trumpOf(2, "H")
    lead = _lead(cards("D7#0", "D7#1"), trump)
    hand = cards("HQ#0", "H8#0", "HJ#0", "H7#0", "C2#0", "D2#0")
    played = cards("HQ#0", "H8#0")
    validateFollow(hand, played, lead, trump)
    assert beats(
        {"cards": played, "pattern": patternOf(played, trump)},
        {"cards": lead["cards"], "pattern": lead["pattern"]},
        lead,
        trump,
    ) is False
    options = enumerateFollows(hand, lead, trump)
    assert any(_ids(option["cards"]) == _ids(played) for option in options)
    assert all(option["kind"] == "discard" for option in options)
    assert any(option["label"].startswith("垫 ") for option in options)


def test_void_can_discard_one_trump_plus_one_side_card():
    """完全缺门时「一张主牌 + 一张副牌」也合法、视为最小、不能赢。"""
    trump = trumpOf(2, "H")
    lead = _lead(cards("D7#0", "D7#1"), trump)
    hand = cards("HQ#0", "S9#0", "HJ#0", "H8#0", "C3#0", "C4#0")
    played = cards("HQ#0", "S9#0")
    validateFollow(hand, played, lead, trump)
    assert beats(
        {"cards": played, "pattern": patternOf(played, trump)},
        {"cards": lead["cards"], "pattern": lead["pattern"]},
        lead,
        trump,
    ) is False


def test_no_trump_level_pair_and_joker_pair_can_ruff():
    """无主局主牌 = 王 + 级牌（07 §1.6）：级牌对能毙，王对更大；普通副牌只能垫。"""
    trump = trumpOf(7, None)
    lead = _lead(cards("H6#0", "H6#1"), trump)
    # 手里没有 ♥，出 ♠2♠2 只是垫牌：合法，但压不过领出
    discard = cards("S2#0", "S2#1")
    validateFollow(discard, discard, lead, trump)
    assert beats(
        {"cards": discard, "pattern": patternOf(discard, trump)},
        {"cards": lead["cards"], "pattern": lead["pattern"]},
        lead,
        trump,
    ) is False
    # 一对级牌（♠7）全主牌、张数与对子数对齐 → 真毙牌、能赢
    levelRuff = cards("S7#0", "S7#1")
    validateFollow(levelRuff, levelRuff, lead, trump)
    assert beats(
        {"cards": levelRuff, "pattern": patternOf(levelRuff, trump)},
        {"cards": lead["cards"], "pattern": lead["pattern"]},
        lead,
        trump,
    ) is True
    # 一对王既能毙、也能赢
    ruff = cards("JOKER_BIG#0", "JOKER_BIG#1")
    validateFollow(ruff, ruff, lead, trump)
    assert beats(
        {"cards": ruff, "pattern": patternOf(ruff, trump)},
        {"cards": lead["cards"], "pattern": lead["pattern"]},
        lead,
        trump,
    ) is True
    # 王对大于级牌对
    assert beats(
        {"cards": ruff, "pattern": patternOf(ruff, trump)},
        {"cards": levelRuff, "pattern": patternOf(levelRuff, trump)},
        lead,
        trump,
    ) is True


def test_ruff_must_not_be_shorter_than_lead():
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1", "H7#0", "H7#1"), trump)
    hand = cards("S2#0", "S2#1", "S3#0", "S3#1")
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("S2#0", "S2#1"), lead, trump)
    assert error.value.code == "WRONG_CARD_COUNT"


# ---------------------------------------------------------------- 跟牌结构


def test_follow_must_use_lead_suit_when_available():
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0"), trump)
    hand = cards("H9#0", "S3#0")
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("S3#0"), lead, trump)
    assert error.value.code == "ILLEGAL_PLAY"
    validateFollow(hand, cards("H9#0"), lead, trump)


def test_follow_tractor_by_total_count_only():
    """领 4 张 主7对+副7对，下家持 AA+KK 必须跟（结构不必相同，07 §5.4 用例 34）。"""
    trump = trumpOf(7, "S")
    lead = _lead(cards("S7#0", "S7#1", "H7#0", "H7#1"), trump)
    hand = cards("SA#0", "SA#1", "SK#0", "SK#1")
    validateFollow(hand, cards("SA#0", "SA#1", "SK#0", "SK#1"), lead, trump)


def test_follow_tractor_without_pairs_falls_back_to_singles():
    """手里一个对子都没有 → 只能跟单（07 §1.6：无对再跟单，视为最小）。"""
    trump = trumpOf(7, "S")
    lead = _lead(cards("S7#0", "S7#1", "H7#0", "H7#1"), trump)
    hand = cards("SA#0", "SK#0", "SQ#0", "SJ#0")
    validateFollow(hand, cards("SA#0", "SK#0", "SQ#0", "SJ#0"), lead, trump)


def test_follow_tractor_must_use_pairs_when_available():
    """手里有 2 个对子却全出单张 → 对子不足，非法（07 §1.6 第 2、3 条）。"""
    trump = trumpOf(7, "S")
    lead = _lead(cards("S7#0", "S7#1", "H7#0", "H7#1"), trump)
    hand = cards("SA#0", "SA#1", "SK#0", "SK#1", "SQ#0", "SJ#0")
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("SA#0", "SK#0", "SQ#0", "SJ#0"), lead, trump)
    assert error.value.code == "ILLEGAL_PLAY"
    validateFollow(hand, cards("SA#0", "SA#1", "SK#0", "SK#1"), lead, trump)


def test_follow_eight_card_tractor_must_fill_all_cards():
    """领 8 张 4 组对子，跟家必须出满 8 张，不能只出 4 张（07 §5.4 用例 35）。"""
    trump = trumpOf(2, "H")  # 主 ♥，黑桃是副牌
    lead = _lead(
        cards("SA#0", "SA#1", "SK#0", "SK#1", "SQ#0", "SQ#1", "SJ#0", "SJ#1"),
        trump,
    )
    hand = cards(
        "S9#0", "S9#1", "S8#0", "S8#1", "S6#0", "S6#1", "S7#0", "S7#1", "S5#0", "S4#0"
    )
    # 只出 66+77（4 张）→ 张数不符
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("S6#0", "S6#1", "S7#0", "S7#1"), lead, trump)
    assert error.value.code == "WRONG_CARD_COUNT"
    # 出满 8 张但只有 2 个对子 → 对子不足
    weak = cards("S9#0", "S9#1", "S8#0", "S8#1", "S5#0", "S4#0", "S6#0", "S7#0")
    with pytest.raises(EngineError) as error:
        validateFollow(hand, weak, lead, trump)
    assert error.value.code == "ILLEGAL_PLAY"
    # 出满 8 张且 4 个对子 → 合法
    strong = cards("S9#0", "S9#1", "S8#0", "S8#1", "S6#0", "S6#1", "S7#0", "S7#1")
    validateFollow(hand, strong, lead, trump)


def test_partial_void_follow_fills_with_side_cards_and_is_legal():
    """领 ♦7♦7♦8♦8，跟家只有 2 张方片 → 必须跟完 2 张方片 + 2 张副牌补足（07 §1.6）。"""
    trump = trumpOf(2, "S")  # 级牌 2，方片 7788 是普通拖拉机
    lead = _lead(cards("D7#0", "D7#1", "D8#0", "D8#1"), trump)
    hand = cards("D9#0", "D9#1", "C3#0", "C4#0")
    played = cards("D9#0", "D9#1", "C3#0", "C4#0")
    validateFollow(hand, played, lead, trump)

    options = enumerateFollows(hand, lead, trump)
    assert any(_ids(option["cards"]) == _ids(played) for option in options)
    assert any(
        option["kind"] == "follow" and _ids(option["cards"]) == _ids(played)
        for option in options
    )

    # 部分缺门的混合垫牌视为最小，不参与比大小（不能赢墩）
    assert beats(
        {"cards": played, "pattern": patternOf(played, trump)},
        {"cards": lead["cards"], "pattern": lead["pattern"]},
        lead,
        trump,
    ) is False


def test_partial_void_follow_requires_all_suit_cards_and_full_count():
    """部分缺门：只出 2 张方片（张数不足）或改出 4 张全副牌（弃方片）均非法。"""
    trump = trumpOf(2, "S")
    lead = _lead(cards("D7#0", "D7#1", "D8#0", "D8#1"), trump)
    hand = cards("D9#0", "D9#1", "C3#0", "C4#0", "C5#0", "C6#0")
    # 张数不足
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("D9#0", "D9#1"), lead, trump)
    assert error.value.code == "WRONG_CARD_COUNT"
    # 出 4 张全副牌、弃掉方片
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("C3#0", "C4#0", "C5#0", "C6#0"), lead, trump)
    assert error.value.code == "ILLEGAL_PLAY"


def test_partial_void_follow_appears_in_engine_legal_actions():
    """引擎 legal_actions 给出部分缺门跟牌动作（前端据此渲染「出牌」按钮）。"""
    trump = trumpOf(2, "S")
    leadCards = cards("D7#0", "D7#1", "D8#0", "D8#1")
    handCards = cards("D9#0", "D9#1", "C3#0", "C4#0")
    engine = engineOf(seed=42)
    engine.start()
    rnd = engine.round
    rnd.trump = trump
    rnd.hands = [[], handCards, [], []]
    rnd.turn = 1
    rnd.lead_cards = leadCards
    rnd.lead_pattern = patternOf(leadCards, trump)
    rnd.plays = [{"seat": 0, "cards": leadCards, "pattern": rnd.lead_pattern}]
    engine.phase = PHASE_PLAY

    actions = engine.legal_actions(1)["actions"]
    expectedIDs = {card.id for card in handCards}
    assert any(
        action["action"] == "play" and set(action["cards"]) == expectedIDs
        for action in actions
    )


def test_follow_count_must_match_lead():
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1"), trump)
    hand = cards("H9#0", "H9#1", "H8#0")
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("H9#0"), lead, trump)
    assert error.value.code == "WRONG_CARD_COUNT"


def test_follow_pair_when_lead_is_pair():
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1"), trump)
    hand = cards("H9#0", "H8#0", "H9#1")
    # 手里有 ♥9 对子，必须跟对子
    validateFollow(hand, cards("H9#0", "H9#1"), lead, trump)
    with pytest.raises(EngineError) as error:
        validateFollow(hand, cards("H9#0", "H8#0"), lead, trump)
    assert error.value.code == "ILLEGAL_PLAY"


def test_follow_single_may_break_pair():
    """领单张时手里只有对子也可拆出一张（07 §1.6：对子必跟对只针对领出含对）。"""
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0"), trump)
    hand = cards("H9#0", "H9#1", "S3#0")
    validateFollow(hand, cards("H9#0"), lead, trump)
    options = enumerateFollows(hand, lead, trump)
    singleIDs = {_ids(option["cards"])[0] for option in options if len(option["cards"]) == 1}
    assert {"H9#0", "H9#1"} <= singleIDs


# ---------------------------------------------------------------- 甩牌


def test_throw_beaten_is_forced_to_smallest_component():
    """甩牌 ♠A♠K♠Q，下家持 ♠A → 强制改出 ♠Q（07 §5.4 用例 4）。"""
    trump = trumpOf(2, "H")
    hand = cards("SA#0", "SK#0", "SQ#0", "D3#0")
    others = [cards("SA#1", "D4#0"), cards("C3#0"), cards("C4#0")]
    result = validateLead(hand, cards("SA#0", "SK#0", "SQ#0"), trump, others, True)
    assert result["corrected"] is True
    assert [card.key for card in result["cards"]] == ["SQ"]
    assert "甩牌被管住" in result["reason"]


def test_throw_not_beaten_plays_all_cards():
    trump = trumpOf(2, "H")
    hand = cards("SA#0", "SK#0", "SQ#0", "D3#0")
    others = [cards("S9#0"), cards("C3#0"), cards("C4#0")]
    result = validateLead(hand, cards("SA#0", "SK#0", "SQ#0"), trump, others, True)
    assert result["corrected"] is False
    assert len(result["cards"]) == 3


def test_throw_beaten_by_ruff_is_corrected():
    """甩的是副牌、对手缺门且主牌够 → 也算被管住（07 §1.6「其余三家都管不住」）。"""
    trump = trumpOf(2, "H")
    hand = cards("SA#0", "SK#0", "SQ#0", "D3#0")
    others = [cards("H5#0", "H6#0", "H7#0"), cards("C3#0"), cards("C4#0")]
    result = validateLead(hand, cards("SA#0", "SK#0", "SQ#0"), trump, others, True)
    assert result["corrected"] is True


def test_throw_beaten_raises_when_strict_disabled():
    trump = trumpOf(2, "H")
    hand = cards("SA#0", "SK#0", "SQ#0")
    others = [cards("SA#1"), cards("C3#0"), cards("C4#0")]
    with pytest.raises(EngineError) as error:
        validateLead(hand, cards("SA#0", "SK#0", "SQ#0"), trump, others, False)
    assert error.value.code == "ILLEGAL_PLAY"


# ---------------------------------------------------------------- 合法动作枚举


def test_enumerate_leads_contains_singles_pairs_and_tractors():
    trump = trumpOf(2, "H")
    hand = cards("SA#0", "SA#1", "SK#0", "SK#1", "H5#0")
    options = enumerateLeads(hand, trump)
    kinds = {option["kind"] for option in options}
    assert "single" in kinds
    assert "pair" in kinds
    assert "tractor" in kinds
    # 甩牌候选不可穷举：另给「任选」动作，允许提交任意选择，由服务端判定/自动改小
    openAction = next(option for option in options if option.get("open"))
    assert openAction["cards"] == []
    assert openAction["label"] == "出牌"


def test_lead_throw_any_selection_is_auto_corrected_to_smallest_component():
    """领出 A♠K♠ 若被对手的 A♠ 管住 → 服务端自动改出最小的 K♠（07 §1.6 strict）。

    Steven 2026-12-15 定稿：A♠K♠ 可以作为甩牌一起出；只有存在比 K 大的同组牌
    （或能毙的牌）时才自动改小出 K♠。
    """
    trump = trumpOf(2, "S")
    hand = cards("SA#0", "SK#0", "S9#0", "C6#0")
    beatenOthers = [cards("SA#1"), cards("C3#0"), cards("C4#0")]
    result = validateLead(hand, cards("SA#0", "SK#0"), trump, beatenOthers, True)
    assert result["corrected"] is True
    assert [card.key for card in result["cards"]] == ["SK"]
    # 无人能管住时，A♠K♠ 原样作为甩牌打出（对手只有更小的同组牌）
    safeOthers = [cards("SQ#0"), cards("C3#0"), cards("C4#0")]
    safe = validateLead(hand, cards("SA#0", "SK#0"), trump, safeOthers, True)
    assert safe["corrected"] is False
    assert [card.key for card in safe["cards"]] == ["SA", "SK"]


def test_engine_legal_actions_include_open_lead_choice():
    """引擎领出 legal 透传 open=true，前端据此放开任意选择（甩牌由服务端判定）。"""
    trump = trumpOf(2, "S")
    handCards = cards("SA#0", "SK#0", "S9#0", "C6#0")
    engine = engineOf(seed=42)
    engine.start()
    rnd = engine.round
    rnd.trump = trump
    rnd.hands = [handCards, [], [], []]
    rnd.turn = 0
    rnd.plays = []
    engine.phase = PHASE_PLAY

    actions = engine.legal_actions(0)["actions"]
    openAction = next(
        action
        for action in actions
        if action["action"] == "play" and action.get("open") and not action["cards"]
    )
    assert openAction["label"] == "出牌"
    assert openAction["kind"] == "throw"


def test_engine_legal_actions_include_open_follow_choice():
    """跟牌候选同样不穷举：legal 追加一条不带 count 的任选动作，由服务端校验。"""
    trump = trumpOf(10, "S")
    engine = engineOf(seed=42)
    engine.start()
    leadCards = cards("H6#0")
    rnd = engine.round
    rnd.trump = trump
    rnd.hands = [
        leadCards,
        cards("H9#0", "H8#0", "S3#0"),
        cards("C4#0"),
        cards("C5#0"),
    ]
    rnd.turn = 1
    rnd.plays = [{"seat": 0, "cards": leadCards, "pattern": patternOf(leadCards, trump)}]
    rnd.lead_cards = leadCards
    rnd.lead_pattern = patternOf(leadCards, trump)
    engine.phase = PHASE_PLAY

    actions = engine.legal_actions(1)["actions"]
    openAction = next(
        action
        for action in actions
        if action["action"] == "play" and action.get("open") and not action["cards"]
    )
    assert openAction["label"] == "出牌"
    assert "count" not in openAction
    # 任选合法跟牌（H9 压不过？升级跟牌不比大小，同花色跟出即合法）由服务端校验后生效
    engine.apply(1, {"action": "play", "cards": ["H9#0"]})


def test_enumerate_follows_returns_only_legal_options():
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1"), trump)
    hand = cards("H9#0", "H8#0", "H9#1", "S3#0")
    options = enumerateFollows(hand, lead, trump)
    assert options
    for option in options:
        validateFollow(hand, option["cards"], lead, trump)
        assert len(option["cards"]) == 2
        assert all(card.suit == "H" for card in option["cards"])


def test_enumerate_follows_minimal_first():
    """枚举第一条是最小合法跟牌（超时自动出牌用的就是它）。"""
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1"), trump)
    hand = cards("H9#0", "H9#1", "H8#0", "H8#1")
    options = enumerateFollows(hand, lead, trump)
    first = options[0]["cards"]
    assert patternOf(first, trump).kind == "pair"
    assert min(card.order for card in first) <= 9


def test_enumerate_follows_includes_ruff_when_void():
    trump = trumpOf(10, "S")
    lead = _lead(cards("H6#0", "H6#1"), trump)
    hand = cards("S2#0", "S2#1", "D3#0")
    options = enumerateFollows(hand, lead, trump)
    assert any(option["kind"] == "ruff" for option in options)


# ---------------------------------------------------------------- 动作 label（改正 #6）


def test_labels_use_chinese_card_names() -> None:
    """`legal.actions[].label` 用中文牌名，不出现 `H9` 这类裸键。"""
    trump = trumpOf(10, "S")
    hand = cards("H9#0", "H9#1", "D4#0")
    leads = [option["label"] for option in enumerateLeads(hand, trump)]
    assert "出 红桃9" in leads
    assert "出一对 红桃9 红桃9" in leads
    assert "出 方片4" in leads

    ## 领对子 ♥6 一对：跟牌 label 仍是中文
    lead = _lead(cards("H6#0", "H6#1"), trump)
    following = [option["label"] for option in enumerateFollows(hand, lead, trump)]
    assert following
    assert all(label.startswith("跟 ") for label in following)
    assert "跟 红桃9 红桃9" in following

    ## 缺门垫牌同样是中文
    voidHand = cards("D4#0", "D3#0")
    options = enumerateFollows(voidHand, lead, trump)
    discards = [option["label"] for option in options if option["cards"]]
    assert discards
    assert all(label.startswith("垫 ") for label in discards)
    free = [option for option in options if not option["cards"] and option.get("count")]
    assert free and free[0]["label"] == "出牌（任选 2 张）"


def test_void_follow_allows_any_same_count_cards():
    """完全缺门：任意同张数组合都合法（垫牌/真毙牌），枚举给出「任选 N 张」动作。

    Steven 2026-12-15 定稿：对方出方片 Q 对、手里没有方片时，应可随便垫任意两张，
    不能只可选枚举候选里的最小组合（如梅花 6 对）。
    """
    trump = trumpOf(2, "S")
    lead = _lead(cards("DQ#0", "DQ#1"), trump)
    hand = cards("C6#0", "C6#1", "S7#0", "H8#0", "JOKER_BIG#0", "JOKER_BIG#1")
    options = enumerateFollows(hand, lead, trump)
    free = next(option for option in options if not option["cards"])
    assert free["count"] == 2
    assert free["label"] == "出牌（任选 2 张）"
    # 任意两张都通过服务端校验：对子、散牌、王对
    for combo in (
        cards("C6#0", "C6#1"),
        cards("S7#0", "H8#0"),
        cards("JOKER_BIG#0", "JOKER_BIG#1"),
    ):
        validateFollow(hand, combo, lead, trump)


def test_void_follow_engine_legal_actions_include_free_choice():
    """引擎 legal_actions 透传「任选 N 张」动作的 count，前端据此放开整手牌。"""
    trump = trumpOf(2, "S")
    leadCards = cards("DQ#0", "DQ#1")
    handCards = cards("C6#0", "C6#1", "S7#0", "H8#0")
    engine = engineOf(seed=42)
    engine.start()
    rnd = engine.round
    rnd.trump = trump
    rnd.hands = [[], handCards, [], []]
    rnd.turn = 1
    rnd.lead_cards = leadCards
    rnd.lead_pattern = patternOf(leadCards, trump)
    rnd.plays = [{"seat": 0, "cards": leadCards, "pattern": rnd.lead_pattern}]
    engine.phase = PHASE_PLAY

    actions = engine.legal_actions(1)["actions"]
    free = next(
        action
        for action in actions
        if action["action"] == "play" and not action["cards"] and action.get("count")
    )
    assert free["count"] == 2
    assert free["kind"] == "discard"
    # 任意选择两张都能真正落下（服务端校验通过、进入下一家）
    events = engine.apply(1, {"action": "play", "cards": ["C6#0", "S7#0"]})
    assert any(event["type"] == "event.played" for event in events)
