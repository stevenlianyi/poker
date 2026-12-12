"""拱猪计分金用例（07 §5.4 的 5、6、6b、6c、7、8、8b、9、9b–9d、10、10b–10g）。

计分口径见 07 §2.8：`w = 未亮 1 / 暗亮 2 / 明亮 4`，猪羊变压器逐张求和，
红桃 A 取最高权重，满贯/满红翻正，空压 `25 × mT`，单局分 ×1。
"""

from __future__ import annotations

from game.families.gongzhu.reveal import isHeart, isPig, isSheep, isTransformer
from game.families.gongzhu.score import settleSeat
from tests.game.gongzhuFixture import REVEAL_BRIGHT, REVEAL_DIM, deckCards


def _pick(cards, predicate) -> list:
    return [card for card in cards if predicate(card)]


def _scoringCards(decks: int) -> dict:
    pool = deckCards(decks)
    return {
        "pigs": _pick(pool, isPig),
        "sheep": _pick(pool, isSheep),
        "hearts": _pick(pool, isHeart),
        "transformers": _pick(pool, isTransformer),
    }


def _captured(decks: int, *, pigs=0, sheep=0, hearts=False, transformers=0) -> list:
    """按数量取分牌（`hearts=True` 表示收齐全部红桃）。"""
    pool = _scoringCards(decks)
    result: list = []
    result += pool["pigs"][:pigs]
    result += pool["sheep"][:sheep]
    result += pool["hearts"] if hearts else []
    result += pool["transformers"][:transformers]
    return result


def _score(decks: int, captured, states=None) -> int:
    return settleSeat(captured, states or {}, decks)["score"]


# ---------------------------------------------------------------- 一副牌


def test_case5_all_hearts_one_deck() -> None:
    """5：一副牌收齐全部红桃（A 未亮）→ 满红翻正 +200。"""
    captured = _captured(1, hearts=True)
    result = settleSeat(captured, {}, 1)
    assert result["all_red"] is True
    assert result["slam"] is False
    assert result["heart"] == 200
    assert result["score"] == 200


def test_case6_slam_one_deck_unrevealed() -> None:
    """6：一副牌收齐全部有分牌、四类全未亮 → +400（猪 100 + 羊 100 + 满红 200，mT=1）。"""
    captured = _captured(1, pigs=1, sheep=1, hearts=True, transformers=1)
    result = settleSeat(captured, {}, 1)
    assert result["slam"] is True
    assert (result["pig"], result["sheep"], result["heart"]) == (100, 100, 200)
    assert result["mt"] == 1
    assert result["score"] == 400


def test_case6b_slam_one_deck_all_dim() -> None:
    """6b：同上但四类全暗亮 → +1600（S=800，mT=2）。"""
    captured = _captured(1, pigs=1, sheep=1, hearts=True, transformers=1)
    states = {card.id: REVEAL_DIM for card in captured}
    result = settleSeat(captured, states, 1)
    assert result["slam"] is True
    assert (result["pig"], result["sheep"], result["heart"]) == (200, 200, 400)
    assert result["s"] == 800
    assert result["mt"] == 2
    assert result["score"] == 1600


def test_case6c_slam_one_deck_all_bright() -> None:
    """6c：同上但四类全明亮 → +6400（S=1600，mT=4）。"""
    captured = _captured(1, pigs=1, sheep=1, hearts=True, transformers=1)
    states = {card.id: REVEAL_BRIGHT for card in captured}
    result = settleSeat(captured, states, 1)
    assert result["slam"] is True
    assert (result["pig"], result["sheep"], result["heart"]) == (400, 400, 800)
    assert result["s"] == 1600
    assert result["mt"] == 4
    assert result["score"] == 6400


def test_case7_transformer_with_zero_point_card() -> None:
    """7：只得 ♣10（未亮）+ ♥2 → 0（非空压，S=0）。"""
    captured = _captured(1, transformers=1) + [card for card in deckCards(1) if card.key == "H2"]
    result = settleSeat(captured, {}, 1)
    assert result["blank_squeeze"] is False
    assert result["s"] == 0
    assert result["score"] == 0


def test_case8_blank_squeeze_bright_one_deck() -> None:
    """8：只得 ♣10 且明亮 → 空压 25 × 4 = +100。"""
    captured = _captured(1, transformers=1)
    result = settleSeat(captured, {captured[0].id: REVEAL_BRIGHT}, 1)
    assert result["blank_squeeze"] is True
    assert result["mt"] == 4
    assert result["score"] == 100


def test_case8b_blank_squeeze_dim_one_deck() -> None:
    """8b：只得 ♣10 且暗亮 → 空压 25 × 2 = +50。"""
    captured = _captured(1, transformers=1)
    result = settleSeat(captured, {captured[0].id: REVEAL_DIM}, 1)
    assert result["blank_squeeze"] is True
    assert result["mt"] == 2
    assert result["score"] == 50


def test_slam_standard_values_one_deck() -> None:
    """一副牌满贯标准值：未亮 400 / 全暗亮 1600 / 全明亮 6400。"""
    captured = _captured(1, pigs=1, sheep=1, hearts=True, transformers=1)
    assert _score(1, captured, {}) == 400
    assert _score(1, captured, {card.id: REVEAL_DIM for card in captured}) == 1600
    assert _score(1, captured, {card.id: REVEAL_BRIGHT for card in captured}) == 6400


# ---------------------------------------------------------------- 两副牌 · 两张猪


def test_case9_two_pigs_dim_and_none() -> None:
    """9：两副 2 张 ♠Q，1 暗亮 + 1 未亮 → −300（−100 × (2+1)）。"""
    pigs = _captured(2, pigs=2)
    states = {pigs[0].id: REVEAL_DIM}
    assert _score(2, pigs, states) == -300


def test_case9b_two_pigs_both_dim() -> None:
    """9b：两副 2 张 ♠Q 都暗亮 → −400。"""
    pigs = _captured(2, pigs=2)
    assert _score(2, pigs, {card.id: REVEAL_DIM for card in pigs}) == -400


def test_case9c_two_pigs_bright_and_dim() -> None:
    """9c：两副 2 张 ♠Q，1 明 1 暗 → −600。"""
    pigs = _captured(2, pigs=2)
    states = {pigs[0].id: REVEAL_BRIGHT, pigs[1].id: REVEAL_DIM}
    assert _score(2, pigs, states) == -600


def test_case9d_two_pigs_both_bright() -> None:
    """9d：两副 2 张 ♠Q 都明亮 → −800（Steven 锚点）。"""
    pigs = _captured(2, pigs=2)
    assert _score(2, pigs, {card.id: REVEAL_BRIGHT for card in pigs}) == -800


def test_two_pigs_all_weight_states() -> None:
    """07 §2.5.1 示例一：none/none −200、dim/none −300、dim/dim −400、bright/dim −600、bright/bright −800。"""
    pigs = _captured(2, pigs=2)
    cases = [
        ({}, -200),
        ({pigs[0].id: REVEAL_DIM}, -300),
        ({pigs[0].id: REVEAL_DIM, pigs[1].id: REVEAL_DIM}, -400),
        ({pigs[0].id: REVEAL_BRIGHT, pigs[1].id: REVEAL_DIM}, -600),
        ({pigs[0].id: REVEAL_BRIGHT, pigs[1].id: REVEAL_BRIGHT}, -800),
    ]
    for states, expected in cases:
        assert _score(2, pigs, states) == expected


# ---------------------------------------------------------------- 两副牌 · 满贯标准值


def test_slam_standard_values_two_decks() -> None:
    """两副牌满贯：未亮 800 / 全暗亮 6400 / 一明一暗 16800 / 全明亮 25600。"""
    captured = _captured(2, pigs=2, sheep=2, hearts=True, transformers=2)
    pigs = _captured(2, pigs=2)
    sheep = _captured(2, sheep=2)
    transformers = _captured(2, transformers=2)
    hearts = _captured(2, hearts=True)
    heartAces = [card for card in hearts if card.key == "HA"]

    noneStates: dict = {}
    assert _score(2, captured, noneStates) == 800

    dimStates = {card.id: REVEAL_DIM for card in captured}
    assert _score(2, captured, dimStates) == 6400

    # 一明一暗：每类两张里一张明亮、一张暗亮
    mixedStates: dict = {}
    for group in (pigs, sheep, transformers, heartAces):
        mixedStates[group[0].id] = REVEAL_BRIGHT
        if len(group) > 1:
            mixedStates[group[1].id] = REVEAL_DIM
    result = settleSeat(captured, mixedStates, 2)
    assert (result["pig"], result["sheep"], result["heart"]) == (600, 600, 1600)
    assert result["s"] == 2800
    assert result["mt"] == 6
    assert result["score"] == 16800

    brightStates = {card.id: REVEAL_BRIGHT for card in captured}
    assert _score(2, captured, brightStates) == 25600


def test_non_slam_bright_pig_and_sheep_cancel() -> None:
    """07 §2.8 非满贯示例：全明亮只收 1 猪 + 1 羊 + 双变压器 → 0 分。"""
    captured = _captured(2, pigs=1, sheep=1, transformers=2)
    states = {card.id: REVEAL_BRIGHT for card in captured}
    result = settleSeat(captured, states, 2)
    assert result["slam"] is False
    assert result["s"] == 0
    assert result["mt"] == 8
    assert result["score"] == 0


# ---------------------------------------------------------------- 两副牌 · 变压器与红桃


def test_case10_transformer_bright_with_hearts() -> None:
    """10：两副双变压器都明亮，另有 −50 红桃（未亮）→ −400（S=−50，mT=8）。"""
    transformers = _captured(2, transformers=2)
    heartAce = [card for card in deckCards(2) if card.key == "HA"][:1]
    captured = transformers + heartAce
    states = {card.id: REVEAL_BRIGHT for card in transformers}
    result = settleSeat(captured, states, 2)
    assert result["s"] == -50
    assert result["mt"] == 8
    assert result["score"] == -400


def test_case10b_transformer_dim_with_sheep() -> None:
    """10b：两副双变压器都暗亮，只收 1 张未亮的羊 → +400（S=100，mT=4）。"""
    captured = _captured(2, sheep=1, transformers=2)
    states = {card.id: REVEAL_DIM for card in _captured(2, transformers=2)}
    result = settleSeat(captured, states, 2)
    assert result["s"] == 100
    assert result["mt"] == 4
    assert result["score"] == 400


def test_case10c_transformer_bright_one_deck_with_sheep() -> None:
    """10c：一副牌 1 张变压器明亮，只收 1 张羊 → +400（S=100，mT=4）。"""
    transformers = _captured(1, transformers=1)
    captured = _captured(1, sheep=1) + transformers
    result = settleSeat(captured, {transformers[0].id: REVEAL_BRIGHT}, 1)
    assert result["mt"] == 4
    assert result["score"] == 400


def test_case10d_transformer_bright_dim_with_sheep() -> None:
    """10d：两副双变压器一明一暗，只收 1 张羊 → +600（S=100，mT=6）。"""
    transformers = _captured(2, transformers=2)
    captured = _captured(2, sheep=1) + transformers
    states = {transformers[0].id: REVEAL_BRIGHT, transformers[1].id: REVEAL_DIM}
    result = settleSeat(captured, states, 2)
    assert result["mt"] == 6
    assert result["score"] == 600


def test_case10e_all_red_with_bright_heart_ace() -> None:
    """10e：两副牌红桃 A 明亮 1 张，收齐全部红桃 → +1600（满红翻正 400×4）。"""
    hearts = _captured(2, hearts=True)
    heartAce = [card for card in hearts if card.key == "HA"][0]
    result = settleSeat(hearts, {heartAce.id: REVEAL_BRIGHT}, 2)
    assert result["all_red"] is True
    assert result["heart"] == 1600
    assert result["score"] == 1600


def test_case10f_blank_squeeze_two_transformers_mixed() -> None:
    """10f：两副只收双变压器（一明一暗），无其它牌 → 空压 150（25 × 6）。"""
    transformers = _captured(2, transformers=2)
    states = {transformers[0].id: REVEAL_BRIGHT, transformers[1].id: REVEAL_DIM}
    result = settleSeat(transformers, states, 2)
    assert result["blank_squeeze"] is True
    assert result["mt"] == 6
    assert result["score"] == 150


def test_case10g_transformer_none_with_sheep() -> None:
    """10g：两副双变压器都未亮，只收 1 张羊 → +100（mT=1，未亮不放大）。"""
    captured = _captured(2, sheep=1, transformers=2)
    result = settleSeat(captured, {}, 2)
    assert result["mt"] == 1
    assert result["score"] == 100


def test_blank_squeeze_scale() -> None:
    """空压 25×mT：单暗 50、单明 100、双暗 100、一明一暗 150、双明 200。"""
    one = _captured(2, transformers=1)
    two = _captured(2, transformers=2)
    assert settleSeat(one, {one[0].id: REVEAL_DIM}, 2)["score"] == 50
    assert settleSeat(one, {one[0].id: REVEAL_BRIGHT}, 2)["score"] == 100
    assert settleSeat(two, {card.id: REVEAL_DIM for card in two}, 2)["score"] == 100
    assert (
        settleSeat(two, {two[0].id: REVEAL_BRIGHT, two[1].id: REVEAL_DIM}, 2)["score"] == 150
    )
    assert settleSeat(two, {card.id: REVEAL_BRIGHT for card in two}, 2)["score"] == 200


def test_heart_weight_uses_max_of_heart_ace() -> None:
    """红桃不逐张、取红桃 A 最高权重（07 §2.5.1 示例三）。

    用「一副牌 13 张红桃」避免触发满红翻正：基础 −200，权重 1/2/4 分别得
    −200 / −400 / −800，两张红桃 A 都明亮仍是 ×4（不会 8）。
    """
    hearts = [card for card in _captured(2, hearts=True) if card.deck == 0]
    heartAces = [card for card in hearts if card.key == "HA"]
    assert settleSeat(hearts, {}, 2)["heart"] == -200
    assert settleSeat(hearts, {heartAces[0].id: REVEAL_DIM}, 2)["heart"] == -400
    assert settleSeat(hearts, {heartAces[0].id: REVEAL_BRIGHT}, 2)["heart"] == -800
    bothBright = {card.id: REVEAL_BRIGHT for card in heartAces}
    assert settleSeat(hearts, bothBright, 2)["heart"] == -800
