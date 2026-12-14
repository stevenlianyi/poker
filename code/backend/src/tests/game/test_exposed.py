"""按席位摊开的已公开牌面（05 §4.5.5、改正 #2 / #3 / #5）。

覆盖三族快照字段 `exposed`：已打出 / 已收 / 分牌归属，以及拱猪结算 `detail` 的兜底。
只碰 `game/` 目录：不连库、不读环境变量、不碰时钟。
"""

from __future__ import annotations

from tests.game.gongzhuFixture import engineOf as gongzhuEngine
from tests.game.guandanFixture import engineOf as guandanEngine
from tests.game.guandanFixture import autoPlayRound as guandanAutoRound
from tests.game.shuangkouFixture import autoPlayRound as shuangkouAutoRound
from tests.game.shuangkouFixture import engineOf as shuangkouEngine


def _gongzhuPlayAll(engine) -> None:
    """把拱猪当前一局打到底（取第一条合法出牌）。"""
    guard = 0
    while engine.settlement() is None:
        seat = engine.currentTurn()
        plays = [item for item in engine.legal_actions(seat)["actions"] if item["action"] == "play"]
        assert plays, f"座位 {seat} 没有合法出牌"
        engine.apply(seat, {"action": "play", "cards": plays[0]["cards"]})
        guard += 1
        assert guard < 1000


def _flat(lists) -> list[str]:
    return [card for item in lists for card in item]


def _kinds(exposed) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in exposed["score_cards"]:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return counts


def test_shuangkou_exposed_keeps_played_and_captured():
    engine = shuangkouEngine(seed=42)
    engine.start()
    shuangkouAutoRound(engine)

    view = engine.public_state(0)
    exposed = view["exposed"]
    assert exposed["played_counts"] == [25] * 4
    assert sum(exposed["captured_counts"]) == 100

    # 5 / 10 / K：两副共 24 张、合计 200 分，且都落在收牌那一席的 captured 里
    assert len(exposed["score_cards"]) == 24
    assert sum(int(item["points"]) for item in exposed["score_cards"]) == 200
    for item in exposed["score_cards"]:
        seat = int(item["seat"])
        assert 0 <= seat < 4
        assert item["card"] in exposed["captured_by_seat"][seat]
        assert item["label"] in ("5", "10", "K")


def test_gongzhu_exposed_marks_score_cards_by_owner():
    engine = gongzhuEngine(seed=2026)
    engine.start()
    _gongzhuPlayAll(engine)

    exposed = engine.public_state(1)["exposed"]
    total = sum(exposed["played_counts"])
    assert total == 104
    assert sum(exposed["captured_counts"]) == 104
    # 两副牌：猪 2、羊 2、变压器 2，红桃非零分 10×2 = 20
    assert _kinds(exposed) == {"pig": 2, "sheep": 2, "transformer": 2, "heart": 20}
    for item in exposed["score_cards"]:
        seat = int(item["seat"])
        assert item["card"] in exposed["captured_by_seat"][seat]
    pig = next(item for item in exposed["score_cards"] if item["kind"] == "pig")
    assert pig["points"] == -100 and pig["label"] == "猪"
    sheep = next(item for item in exposed["score_cards"] if item["kind"] == "sheep")
    assert sheep["points"] == 100 and sheep["label"] == "羊"


def test_gongzhu_result_view_keeps_detail_after_settle():
    engine = gongzhuEngine(seed=7)
    engine.start()
    _gongzhuPlayAll(engine)

    view = engine.public_state(0)
    result = view["result"]
    assert result is not None
    detail = result["detail"]
    assert detail and len(detail["seats"]) == 4
    assert isinstance(detail["seats"][0]["score_cards"], list)
    assert detail["reveal"]


def test_guandan_exposed_only_has_played_cards():
    engine = guandanEngine()
    engine.start()
    guandanAutoRound(engine)

    view = engine.public_state(2)
    exposed = view["exposed"]
    # 108 张要么在某家手里、要么已经打出（贡牌换手不影响这个恒等式）
    assert sum(exposed["played_counts"]) + sum(view["hand_count"]) == 108
    assert exposed["captured_counts"] == [0, 0, 0, 0]
    assert exposed["score_cards"] == []


def test_exposed_is_public_and_handless_for_spectator():
    for engine in (shuangkouEngine(seed=3), gongzhuEngine(seed=3), guandanEngine()):
        engine.start()
        viewer = engine.public_state(0)["exposed"]
        spectator = engine.public_state(None)["exposed"]
        assert viewer == spectator
        assert engine.public_state(None)["hand"] == []


def test_played_accumulates_before_capture():
    """收墩后 `plays` 清空，但摊牌区的「已打出」必须留着（重连补齐靠它）。"""
    engine = gongzhuEngine(seed=11)
    engine.start()
    seat = engine.currentTurn()
    action = next(
        item for item in engine.legal_actions(seat)["actions"] if item["action"] == "play"
    )
    engine.apply(seat, {"action": "play", "cards": action["cards"]})
    exposed = engine.public_state(0)["exposed"]
    assert sum(exposed["played_counts"]) == len(action["cards"])
    assert sum(exposed["captured_counts"]) == 0
