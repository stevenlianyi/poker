"""拱猪亮牌三态、逼亮与暗亮隐私（07 §2.5、§2.5.1、§2.10）。

验收口径：
  - 每张可亮牌独立三态 `none/dim/bright`，不得整类合并；
  - 暗亮**不得向他人泄露牌面**：快照与事件都只给「n 张暗亮」；
  - 已亮 4N−1 张时第 4N 张强制明亮（一副牌即「第 4 张亮起时自动补亮」）；
  - I2 拍板：显式「不亮牌」（`reveal_skip`）按座位整局生效，**逼亮不设豁免**，
    四家都表态后亮牌窗自动关闭（07 §5.4 金用例 9m/9n）。
"""

from __future__ import annotations

import json

import pytest

from game.base import EngineError
from game.cards import buildDeck
from game.families.gongzhu.reveal import (
    REVEAL_BRIGHT,
    REVEAL_DIM,
    REVEAL_NONE,
    countStates,
    forcedCard,
    initialStates,
    isRevealable,
    revealableIDs,
)
from tests.game.gongzhuFixture import cardMap, engineOf


def test_every_revealable_card_has_own_state() -> None:
    """两副 8 张可亮牌（2 猪 + 2 羊 + 2 变压器 + 2 红桃 A）各有一份状态。"""
    deck = buildDeck(2)
    states = initialStates(deck)
    assert len(states) == 8
    assert set(states.values()) == {REVEAL_NONE}
    assert len(revealableIDs(deck)) == 8


def test_count_states_splits_bright_and_dim() -> None:
    states = {"SQ#0": REVEAL_BRIGHT, "SQ#1": REVEAL_DIM, "DJ#0": REVEAL_DIM, "C10#0": REVEAL_NONE}
    assert countStates(states) == {"bright": 1, "dim": 2}


def test_forced_card_triggers_on_last_pending() -> None:
    """4N−1 张已亮时只剩最后一张待亮。"""
    states = {"A": REVEAL_BRIGHT, "B": REVEAL_DIM, "C": REVEAL_BRIGHT, "D": REVEAL_NONE}
    assert forcedCard(states) == "D"
    states["D"] = REVEAL_BRIGHT
    assert forcedCard(states) is None


def _handsOf(engine) -> dict[int, list[str]]:
    """`to_state()` 的手牌（座位键是字符串，这里统一转成 int）。"""
    raw = engine.to_state()["round"]["hands"]
    return {int(seat): list(cardIDs) for seat, cardIDs in raw.items()}


def test_forced_reveal_fires_on_fourth_card_one_deck() -> None:
    """一副牌：前 3 张可亮牌亮出后，第 4 张自动补亮并广播 `event.reveal_forced`。"""
    engine = engineOf(seed=7, decks=1)
    engine.start()
    hands = _handsOf(engine)
    table = cardMap(1)
    pending = [
        cardID
        for seat in sorted(hands)
        for cardID in hands[seat]
        if isRevealable(table[cardID])
    ]
    assert len(pending) == 4

    forcedEvents: list[dict] = []
    for cardID in pending[:3]:
        owner = next(seat for seat in sorted(hands) if cardID in hands[seat])
        events = engine.apply(owner, {"action": "reveal", "mode": "bright", "cards": [cardID]})
        forcedEvents += [event for event in events if event["type"] == "event.reveal_forced"]

    assert len(forcedEvents) == 1
    assert forcedEvents[0]["data"]["card"] == pending[3]
    assert engine.to_state()["round"]["reveal"][pending[3]] == REVEAL_BRIGHT


def test_dim_reveal_does_not_leak_card_face() -> None:
    """暗亮只给张数：他人快照与事件都不得出现该牌面（07 §2.5.1）。"""
    engine = engineOf(seed=11)
    engine.start()
    hands = _handsOf(engine)
    table = cardMap(2)
    target = None
    for seat in sorted(hands):
        for cardID in hands[seat]:
            if isRevealable(table[cardID]):
                target = (seat, cardID)
                break
        if target:
            break
    seat, cardID = target

    events = engine.apply(seat, {"action": "reveal", "mode": "dim", "cards": [cardID]})
    revealed = [event for event in events if event["type"] == "event.revealed"][0]
    assert revealed["data"]["cards"] is None
    assert revealed["data"]["count"] == 1
    assert cardID not in json.dumps(revealed["data"], ensure_ascii=False)

    otherSeat = (seat + 1) % 4
    otherState = json.dumps(engine.public_state(otherSeat), ensure_ascii=False)
    assert f'"{cardID}"' not in otherState
    assert cardID not in otherState

    ownState = engine.public_state(seat)
    assert cardID in ownState["hand"]
    seatView = [item for item in ownState["seats"] if item["seat"] == seat][0]
    assert seatView["reveal"] == {"bright": 0, "dim": 1}
    assert seatView["bright_cards"] == []


def test_bright_reveal_is_public() -> None:
    """明亮 = 亮出牌面，所有人快照都能看到该牌。"""
    engine = engineOf(seed=11)
    engine.start()
    hands = _handsOf(engine)
    table = cardMap(2)
    seat = sorted(hands)[0]
    cardID = next(card for card in hands[seat] if isRevealable(table[card]))

    engine.apply(seat, {"action": "reveal", "mode": "bright", "cards": [cardID]})
    for viewer in range(4):
        state = engine.public_state(viewer)
        seatView = [item for item in state["seats"] if item["seat"] == seat][0]
        assert cardID in seatView["bright_cards"]
        assert seatView["reveal"]["bright"] == 1


def test_dim_rejected_when_allow_dim_reveal_false() -> None:
    """`allow_dim_reveal=false` 时只能明亮（07 §2.11）。"""
    engine = engineOf(seed=11, allow_dim_reveal=False)
    engine.start()
    hands = _handsOf(engine)
    table = cardMap(2)
    seat = sorted(hands)[0]
    cardID = next(card for card in hands[seat] if isRevealable(table[card]))
    with pytest.raises(EngineError) as info:
        engine.apply(seat, {"action": "reveal", "mode": "dim", "cards": [cardID]})
    assert info.value.code == "BAD_REVEAL"
    engine.apply(seat, {"action": "reveal", "mode": "bright", "cards": [cardID]})


def test_reveal_rejected_after_first_lead() -> None:
    """开局后不可亮（07 §2.5「时机」）。"""
    engine = engineOf(seed=21)
    engine.start()
    seat = engine.currentTurn()
    plays = [item for item in engine.legal_actions(seat)["actions"] if item["action"] == "play"]
    engine.apply(seat, {"action": "play", "cards": plays[0]["cards"]})

    hands = _handsOf(engine)
    table = cardMap(2)
    target = None
    for other in sorted(hands):
        for cardID in hands[other]:
            if isRevealable(table[cardID]):
                target = (other, cardID)
                break
        if target:
            break
    if target is None:
        pytest.skip("本局可亮牌已全部亮出")
    with pytest.raises(EngineError) as info:
        engine.apply(target[0], {"action": "reveal", "mode": "bright", "cards": [target[1]]})
    assert info.value.code == "REVEAL_CLOSED"


def test_reveal_not_revealable_card() -> None:
    """只有猪、羊、变压器、红桃 A 可亮。"""
    engine = engineOf(seed=11)
    engine.start()
    hands = _handsOf(engine)
    table = cardMap(2)
    seat = sorted(hands)[0]
    plain = next(card for card in hands[seat] if not isRevealable(table[card]))
    with pytest.raises(EngineError) as info:
        engine.apply(seat, {"action": "reveal", "mode": "bright", "cards": [plain]})
    assert info.value.code == "BAD_REVEAL"


def test_reveal_recorded_in_settlement_detail() -> None:
    """亮出的牌打出后，结算明细与快照计数仍然保留（不因手牌清空而丢失）。"""
    engine = engineOf(seed=11)
    engine.start()
    hands = _handsOf(engine)
    table = cardMap(2)
    seat = sorted(hands)[0]
    cardID = next(card for card in hands[seat] if isRevealable(table[card]))
    engine.apply(seat, {"action": "reveal", "mode": "bright", "cards": [cardID]})

    guard = 0
    while engine.settlement() is None:
        current = engine.currentTurn()
        plays = [
            item
            for item in engine.legal_actions(current)["actions"]
            if item["action"] == "play"
        ]
        engine.apply(current, {"action": "play", "cards": plays[0]["cards"]})
        guard += 1
        assert guard < 400

    detail = engine.settlement()["detail"]
    assert cardID in detail["reveal"][str(seat)]["bright"]
    assert detail["reveal"][str(seat)]["dim"] == 0


# ---------------------------------------------------------------- I2 不亮牌


def _ownerOf(hands: dict[int, list[str]], cardID: str) -> int:
    return next(seat for seat in sorted(hands) if cardID in hands[seat])


def _pendingOf(engine, handSeat: int) -> list[str]:
    hands = _handsOf(engine)
    table = cardMap(engine.decks)
    return [cardID for cardID in hands[handSeat] if isRevealable(table[cardID])]


def test_explicit_skip_hides_reveal_buttons_and_keeps_state_none() -> None:
    """显式「不亮牌」：动作文案带对象，按座位整局生效，且不新增第四态（07 §2.5）。"""
    engine = engineOf(seed=11)
    engine.start()
    hands = _handsOf(engine)
    seat = sorted(hands)[0]
    pending = _pendingOf(engine, seat)
    assert pending

    actions = engine.legal_actions(seat)["actions"]
    skips = [item for item in actions if item["action"] == "reveal_skip"]
    assert len(skips) == 1
    # 文案必须带对象，与升级「不亮主」区分（05 §4.5.2）
    assert skips[0]["label"] == "不亮牌"

    events = engine.apply(seat, {"action": "reveal_skip", "cards": []})
    skippedEvents = [event for event in events if event["type"] == "event.reveal_skipped"]
    assert len(skippedEvents) == 1
    assert skippedEvents[0]["data"]["seat"] == seat
    assert seat in engine.to_state()["round"]["reveal_skipped"]

    # 不亮只是「表态」，牌仍记 none（权重 1），不改权重表
    states = engine.to_state()["round"]["reveal"]
    assert all(states[cardID] == REVEAL_NONE for cardID in pending)

    after = engine.legal_actions(seat)["actions"]
    assert [item for item in after if item["action"] in ("reveal", "reveal_skip")] == []


def test_skipped_seat_cannot_reveal_again() -> None:
    """不亮之后同座位不能再亮（按座位整局语义）。"""
    engine = engineOf(seed=11)
    engine.start()
    hands = _handsOf(engine)
    seat = sorted(hands)[0]
    cardID = _pendingOf(engine, seat)[0]
    engine.apply(seat, {"action": "reveal_skip", "cards": []})
    assert engine.round.reveal_open  # 其他座位还有可亮牌，亮牌窗仍开
    with pytest.raises(EngineError) as info:
        engine.apply(seat, {"action": "reveal", "mode": "bright", "cards": [cardID]})
    assert info.value.code == "BAD_REVEAL"


def test_skipped_seat_is_still_forced_on_last_card() -> None:
    """拍板口径（07 §5.4 金用例 9m）：逼亮**不设豁免**。

    一副牌 4 张可亮牌：座位先「不亮牌」，其余三家把另 3 张亮出后，
    第 4 张（属于已声明不亮的座位）仍被强制明亮。
    """
    engine = engineOf(seed=7, decks=1)
    engine.start()
    hands = _handsOf(engine)
    table = cardMap(1)
    pending = [
        cardID
        for seat in sorted(hands)
        for cardID in hands[seat]
        if isRevealable(table[cardID])
    ]
    assert len(pending) == 4

    skipSeat = _ownerOf(hands, pending[0])
    engine.apply(skipSeat, {"action": "reveal_skip", "cards": []})

    forcedEvents: list[dict] = []
    for cardID in pending[1:]:
        owner = _ownerOf(hands, cardID)
        assert owner != skipSeat
        events = engine.apply(owner, {"action": "reveal", "mode": "bright", "cards": [cardID]})
        forcedEvents += [event for event in events if event["type"] == "event.reveal_forced"]

    assert len(forcedEvents) == 1
    assert forcedEvents[0]["data"]["card"] == pending[0]
    assert forcedEvents[0]["data"]["seat"] == skipSeat
    assert engine.to_state()["round"]["reveal"][pending[0]] == REVEAL_BRIGHT


def test_reveal_window_closes_when_all_seats_declare() -> None:
    """拍板口径（07 §5.4 金用例 9n）：四家都表态后亮牌窗自动关闭，能直接出牌。"""
    engine = engineOf(seed=11)
    engine.start()
    hands = _handsOf(engine)
    skippedSeats: list[int] = []
    events: list[dict] = []
    for seat in sorted(hands):
        if not _pendingOf(engine, seat):
            continue
        skippedSeats.append(seat)
        events += engine.apply(seat, {"action": "reveal_skip", "cards": []})

    closed = [event for event in events if event["type"] == "event.reveal_closed"]
    assert len(closed) == 1
    assert engine.phaseView() == "play"
    assert engine.round.reveal_open is False

    reveal = engine.public_state(0)["reveal"]
    assert reveal["open"] is False
    assert reveal["skipped_seats"] == skippedSeats
    assert reveal["pending_seats"] == []

    turn = engine.currentTurn()
    plays = [item for item in engine.legal_actions(turn)["actions"] if item["action"] == "play"]
    assert plays

    with pytest.raises(EngineError) as info:
        engine.apply(skippedSeats[0], {"action": "reveal_skip", "cards": []})
    assert info.value.code == "REVEAL_CLOSED"


def test_skip_not_allowed_when_allow_no_reveal_false() -> None:
    """`allow_no_reveal=false` 时不提供也不接受「不亮牌」（07 §2.11）。"""
    engine = engineOf(seed=11, allow_no_reveal=False)
    engine.start()
    hands = _handsOf(engine)
    seat = sorted(hands)[0]
    assert _pendingOf(engine, seat)

    actions = engine.legal_actions(seat)["actions"]
    assert [item for item in actions if item["action"] == "reveal_skip"] == []
    assert [item for item in actions if item["action"] == "reveal"]

    with pytest.raises(EngineError) as info:
        engine.apply(seat, {"action": "reveal_skip", "cards": []})
    assert info.value.code == "BAD_REVEAL"
