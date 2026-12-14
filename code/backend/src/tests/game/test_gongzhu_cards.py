"""拱猪牌具与发牌（07 §2.2、§2.4；03 §5.4）。

验收口径：两副 104 张、每人 26；一副 52 张、每人 13；无王；
同一 `seed` 两次发牌必须完全一致（回放/仲裁基线）。
"""

from __future__ import annotations

from game.cards import (
    SUIT_JOKER,
    buildDeck,
    cardID,
    cardText,
    cardsText,
    deal,
    rankLabel,
    shuffle,
    suitName,
)
from tests.game.gongzhuFixture import engineOf


def test_two_decks_shape() -> None:
    """两副 104 张、每人 26、无王。"""
    deck = buildDeck(2)
    assert len(deck) == 104
    assert all(card.suit != SUIT_JOKER for card in deck)
    hands = deal(deck, 4)
    assert [len(hand) for hand in hands] == [26, 26, 26, 26]
    assert sorted(card.id for hand in hands for card in hand) == sorted(card.id for card in deck)


def test_one_deck_shape() -> None:
    """一副 52 张、每人 13、无王。"""
    deck = buildDeck(1)
    assert len(deck) == 52
    assert all(card.suit != SUIT_JOKER for card in deck)
    hands = deal(deck, 4)
    assert [len(hand) for hand in hands] == [13, 13, 13, 13]


def test_card_ids_unique_and_key_format() -> None:
    """牌实例 ID 唯一，形如 `SQ#0`；同点数跨副不合并。"""
    deck = buildDeck(2)
    ids = [card.id for card in deck]
    assert len(set(ids)) == 104
    assert cardID("S", 12, 1) == "SQ#1"
    assert cardID("C", 15, 0) == "C2#0"
    assert rankLabel(15) == "2"
    assert rankLabel(10) == "10"
    assert {card.id for card in deck if card.key == "SQ"} == {"SQ#0", "SQ#1"}


def test_card_text_is_chinese() -> None:
    """牌键 → 中文叫法（改正 #6）：`C9` → 梅花9、`D4` → 方片4、王按大小。"""
    assert cardText("C9") == "梅花9"
    assert cardText("D4") == "方片4"
    assert cardText("S10") == "黑桃10"
    assert cardText("SQ#0") == "黑桃Q"
    assert cardText("JOKER_BIG") == "大王"
    assert cardText("JOKER_SMALL") == "小王"
    # 花色口径固定为「梅花 / 方片」，不得出现「草花 / 方块 / 红心」
    assert suitName("C") == "梅花"
    assert suitName("D") == "方片"
    # 多张牌以空格分隔；未知键原样返回，不猜规则
    assert cardsText([cardID("C", 9), cardID("D", 4)]) == "梅花9 方片4"
    assert cardText("BACK_BLUE") == "BACK_BLUE"


def test_shuffle_is_deterministic_per_seed() -> None:
    """同 seed 两次洗牌一致，不同 seed 不同序。"""
    deck = buildDeck(2)
    first = [card.id for card in shuffle(deck, 830244719)]
    second = [card.id for card in shuffle(deck, 830244719)]
    other = [card.id for card in shuffle(deck, 830244720)]
    assert first == second
    assert first != other
    assert sorted(first) == sorted(card.id for card in deck)


def test_engine_deal_repeatable_with_same_seed() -> None:
    """同一 seed 两次开局（引擎级）发牌完全一致。"""
    first = engineOf(seed=830244719)
    first.start()
    second = engineOf(seed=830244719)
    second.start()
    assert first.to_state()["round"]["hands"] == second.to_state()["round"]["hands"]
    assert first.to_state()["round"]["seed"] == second.to_state()["round"]["seed"]


def test_engine_deal_differs_with_other_seed() -> None:
    first = engineOf(seed=1)
    first.start()
    second = engineOf(seed=2)
    second.start()
    assert first.to_state()["round"]["hands"] != second.to_state()["round"]["hands"]


def test_round_seed_is_base_seed_plus_round_no() -> None:
    """03 §5.3：每局 `seed = pk_game.seed + round_no`。"""
    engine = engineOf(seed=1000)
    engine.start()
    assert engine.to_state()["round"]["seed"] == 1001
