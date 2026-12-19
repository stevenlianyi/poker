"""拱猪引擎状态机与事件（07 §5.1；03 §5.3、§5.5）。

覆盖：
  - `INIT → DEAL → REVEAL → PLAY → SETTLE` 与 `PLAY` 内 `LEAD/FOLLOW`；
  - 一局 26 轮 / 104 步打完并产出 `RoundSettlement`；
  - 同 seed 重放结果一致（事件序列与分差完全一致）；
  - 首引归属（首局 ♣2、后续得猪者）、亮牌窗关闭时机、非法动作不推进状态。
"""

from __future__ import annotations

import json

import pytest

from game.base import EngineError
from game.cards import RANK_TWO, SUIT_CLUB
from game.families.gongzhu.reveal import isRevealable
from tests.game.gongzhuFixture import cardMap, engineOf


def _playAll(engine) -> list[dict]:
    """自动打完当前局，返回累计事件列表。"""
    events: list[dict] = []
    guard = 0
    while engine.settlement() is None:
        seat = engine.currentTurn()
        plays = [item for item in engine.legal_actions(seat)["actions"] if item["action"] == "play"]
        assert plays, f"座位 {seat} 没有合法出牌"
        events += engine.apply(seat, {"action": "play", "cards": plays[0]["cards"]})
        guard += 1
        assert guard < 1000
    return events


def test_round_lifecycle_and_events() -> None:
    """一局可完整打完：104 步、26 次收口、事件类型齐全。"""
    engine = engineOf(seed=2026)
    events = engine.start()
    assert [item["type"] for item in events][0] == "event.dealt"
    events += _playAll(engine)

    types = [item["type"] for item in events]
    assert types.count("event.played") == 104
    assert types.count("event.trick_settled") == 26
    assert types.count("event.round_settled") == 1
    assert "event.reveal_closed" in types
    assert "event.phase_changed" in types

    settlement = engine.settlement()
    assert settlement["round_no"] == 1
    assert settlement["score_unit"] == "point"
    assert len(settlement["score_delta"]) == 4
    # 一副/两副牌的分差之和恒等于「全部红桃基础分」+「猪羊相抵」= 红桃合计
    assert sum(settlement["score_delta"]) == -400
    assert sum(item["captured_count"] for item in settlement["detail"]["seats"]) == 104


def test_settlement_shape_matches_round_settlement() -> None:
    """`RoundSettlement`（03 §5.3）字段齐全，可直接落库。"""
    engine = engineOf(seed=7)
    engine.start()
    _playAll(engine)
    settlement = engine.settlement()
    for key in (
        "round_no",
        "score_unit",
        "score_delta",
        "winner_team_no",
        "winner_seat",
        "detail",
        "summary",
        "match_over",
        "match_end_reason",
    ):
        assert key in settlement
    assert settlement["winner_team_no"] == 0
    assert settlement["detail"]["dealer_seat"] in range(4)
    assert settlement["detail"]["ranking"][0]["rank"] == 1
    # 单局赢家 = 本局分最高者（07 §2.11「正分为赢」）；单局场次里它同时是累计分第一
    deltas = settlement["score_delta"]
    assert settlement["winner_seat"] == max(range(4), key=lambda seat: (deltas[seat], -seat))
    assert settlement["winner_seat"] == settlement["detail"]["ranking"][0]["seat"]
    assert settlement["detail"]["ranking"][0]["total"] == max(deltas)


def test_winner_is_positive_score_not_lowest() -> None:
    """「正分为赢、负分输」：赢家是最高分座位，`winCount` 只在正分胜时累加（07 §2.11）。"""
    engine = engineOf(seed=42, round_limit=0, target_score=0)
    engine.start()
    _playAll(engine)
    settlement = engine.settlement()
    deltas = settlement["score_delta"]
    winnerSeat = settlement["winner_seat"]
    assert deltas[winnerSeat] == max(deltas)
    expected = [0, 0, 0, 0]
    if max(deltas) > 0:  # 无人正分时本局无赢家
        for seat, value in enumerate(deltas):
            if value == max(deltas):
                expected[seat] = 1
    assert engine.session.winCounts() == expected


def test_same_seed_replay_is_identical() -> None:
    """同一 `(snapshot, seed, actions)` 必得同一 `(state, events, settlement)`（03 §5.2）。"""
    first = engineOf(seed=830244719)
    second = engineOf(seed=830244719)
    firstEvents = first.start() + _playAll(first)
    secondEvents = second.start() + _playAll(second)
    assert [item["type"] for item in firstEvents] == [item["type"] for item in secondEvents]
    assert first.settlement()["score_delta"] == second.settlement()["score_delta"]
    assert first.to_state()["round"] == second.to_state()["round"]


def test_first_lead_holder_of_club_two_may_lead_any_legal_card() -> None:
    """首局持 ♣2 者先出，但首引可出任意结构合法的牌（07 §2.4）。"""
    engine = engineOf(seed=5)
    engine.start()
    hands = {int(seat): ids for seat, ids in engine.to_state()["round"]["hands"].items()}
    table = cardMap(2)
    holders = [
        seat
        for seat, ids in hands.items()
        if any(
            table[cardID].suit == SUIT_CLUB and table[cardID].rank == RANK_TWO for cardID in ids
        )
    ]
    assert engine.currentTurn() == min(holders)

    seat = engine.currentTurn()
    nonClubTwo = next(
        cardID
        for cardID in hands[seat]
        if not (table[cardID].suit == SUIT_CLUB and table[cardID].rank == RANK_TWO)
    )
    engine.apply(seat, {"action": "play", "cards": [nonClubTwo]})
    assert engine.public_state(seat)["sub_phase"] == "follow"


def test_legal_actions_include_open_play_fallback_for_turn_seat() -> None:
    """枚举只是候选：轮到出牌的座位另有一条任选 play，提交后由服务端校验。"""
    engine = engineOf(seed=5)
    engine.start()
    seat = engine.currentTurn()
    actions = engine.legal_actions(seat)["actions"]
    openActions = [
        item for item in actions if item["action"] == "play" and item.get("open") is True
    ]
    assert len(openActions) == 1
    assert openActions[0]["cards"] == [] and "count" not in openActions[0]
    other = (seat + 1) % 4
    assert all(
        item["action"] != "play" for item in engine.legal_actions(other)["actions"]
    )


def test_illegal_action_does_not_advance_state() -> None:
    """非法动作不改变轮次、不关亮牌窗（引擎拒绝后状态原地不动）。"""
    engine = engineOf(seed=5)
    engine.start()
    seat = engine.currentTurn()
    before = json.dumps(engine.to_state(), sort_keys=True)
    with pytest.raises(EngineError):
        engine.apply((seat + 1) % 4, {"action": "play", "cards": []})
    assert json.dumps(engine.to_state(), sort_keys=True) == before
    assert engine.public_state(seat)["phase"] == "reveal"


def test_pass_is_rejected() -> None:
    """拱猪没有「过」（04 §9.3）。"""
    engine = engineOf(seed=5)
    engine.start()
    with pytest.raises(EngineError) as info:
        engine.apply(engine.currentTurn(), {"action": "pass"})
    assert info.value.code == "PASS_NOT_ALLOWED"


def test_public_state_hides_other_hands() -> None:
    """快照只给自己的手牌，其余座位只有张数（04 §9.6）。"""
    engine = engineOf(seed=5)
    engine.start()
    for seat in range(4):
        state = engine.public_state(seat)
        assert len(state["hand"]) == 26
        for other in range(4):
            if other == seat:
                continue
            otherIDs = engine.to_state()["round"]["hands"][str(other)]
            dumped = json.dumps(state, ensure_ascii=False)
            assert not any(f'"{cardID}"' in dumped for cardID in otherIDs)


def test_reveal_labels_use_chinese_card_names() -> None:
    """明亮 / 暗亮按钮同样给中文牌名（改正 #6）。"""
    engine = engineOf(seed=7, decks=1)
    engine.start()
    hands = {int(seat): list(ids) for seat, ids in engine.to_state()["round"]["hands"].items()}
    table = cardMap(1)
    owner = next(
        seat
        for seat in sorted(hands)
        for cardID in hands[seat]
        if isRevealable(table[cardID])
    )
    labels = [
        item["label"]
        for item in engine.legal_actions(owner)["actions"]
        if item["action"] == "reveal"
    ]
    assert labels
    assert any(label.startswith("明亮 ") for label in labels)
    assert any(label.startswith("暗亮 ") for label in labels)
    for label in labels:
        face = label.split(" ", 1)[1]
        assert face[0] in "黑红梅方" or face in ("大王", "小王")


def test_legal_actions_only_for_current_seat() -> None:
    """只有轮到的座位有出牌候选（04 §9.6 `legal` 是服务端判定结果）。"""
    engine = engineOf(seed=5)
    engine.start()
    current = engine.currentTurn()
    for seat in range(4):
        actions = engine.legal_actions(seat)["actions"]
        playActions = [item for item in actions if item["action"] == "play"]
        if seat == current:
            assert playActions
        else:
            assert playActions == []


def test_second_round_leader_is_pig_holder() -> None:
    """后续每局由上局得猪者先出（07 §2.4）。"""
    engine = engineOf(seed=77, round_limit=0, target_score=0)
    engine.start()
    _playAll(engine)
    settlement = engine.settlement()
    captured = engine.to_state()["round"]["captured"]
    table = cardMap(2)
    pigSeats = [
        int(seat)
        for seat, ids in captured.items()
        if any(table[cardID].key == "SQ" for cardID in ids)
    ]
    engine.nextRound()
    assert engine.currentTurn() == min(pigSeats)
    assert settlement["round_no"] == 1


def test_two_decks_has_pair_leads() -> None:
    """两副牌允许领对子（07 §2.6），一副牌不允许。"""
    from game.families.gongzhu.validate import enumerateLeads

    engine = engineOf(seed=3)
    engine.start()
    table = cardMap(2)
    hands = {
        int(seat): [table[cardID] for cardID in ids]
        for seat, ids in engine.to_state()["round"]["hands"].items()
    }
    pairHands = [
        hand
        for hand in hands.values()
        if len({(card.suit, card.rank) for card in hand}) < len(hand)
    ]
    assert pairHands, "两副牌的手牌里应当能组出对子"
    for hand in pairHands:
        options = enumerateLeads(hand, 2, {}, set())
        assert any(item["kind"] == "pair" for item in options)

    oneDeck = engineOf(seed=3, decks=1)
    oneDeck.start()
    tableOne = cardMap(1)
    handOne = [tableOne[cardID] for cardID in oneDeck.to_state()["round"]["hands"]["0"]]
    assert all(item["kind"] != "pair" for item in enumerateLeads(handOne, 1, {}, set()))
