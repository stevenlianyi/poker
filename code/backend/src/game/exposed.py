"""按席位公开的摊牌数据（05 §4.5.5）：三族同形状，族差异只放子字段。

    exposed = {
      "played_by_seat":   [[cardID, ...] × 4],  # 本局该席已打出的牌（含已被收走的）
      "captured_by_seat": [[cardID, ...] × 4],  # 已收进该席的牌；掼蛋无收牌，恒空
      "played_counts":    [n × 4],
      "captured_counts":  [n × 4],
      "score_cards":      [{seat, card, kind, label, points}],  # 分牌归属（拱猪 / 双扣）
    }

红线（04 §9.6、05 §4.5.5）：这里只放**已公开**的牌面——打出的、收走的、明亮/贡牌/底牌；
他人手牌永不进这个结构，暗亮仍只给计数（07 §2.5.1）。
"""

from __future__ import annotations

__all__ = ["SEAT_COUNT", "exposedView", "lastTrickView", "seatLists"]

SEAT_COUNT = 4


def seatLists(raw) -> list[list[str]]:
    """按座位规整成 4 个牌 ID 列表：缺座位补空、多座位丢弃。"""
    seats = list(raw or ())
    return [
        [str(card) for card in (seats[seat] if seat < len(seats) else ()) or ()]
        for seat in range(SEAT_COUNT)
    ]


def exposedView(*, played, captured=None, scoreCards=None) -> dict:
    """拼 `exposed` 段：`scoreCards` 每项需自带 `seat`（归属座位）。"""
    playedBySeat = seatLists(played)
    capturedBySeat = seatLists(captured)
    return {
        "played_by_seat": playedBySeat,
        "captured_by_seat": capturedBySeat,
        "played_counts": [len(item) for item in playedBySeat],
        "captured_counts": [len(item) for item in capturedBySeat],
        "score_cards": [dict(item) for item in (scoreCards or ())],
    }


def lastTrickView(*, trickNo, leadSeat, winnerSeat, winnerTeamNo, points, plays, passed=None) -> dict:
    """最近一墩已结算的公开视图（04 §9.6、05 §4.5.5）。

    形状：`{trick_no, lead_seat, winner_seat, winner_team_no, points,
    plays:[{seat,cards}], passed:[seat]}`。`passed` 仅掼蛋有意义（本轮已过座位），
    其余族给空数组；不包含任何未公开手牌。
    """
    return {
        "trick_no": int(trickNo),
        "lead_seat": leadSeat,
        "winner_seat": winnerSeat,
        "winner_team_no": int(winnerTeamNo),
        "points": int(points),
        "plays": [
            {
                "seat": int(play["seat"]),
                "cards": [str(card) for card in (play.get("cards") or ())],
            }
            for play in (plays or ())
        ],
        "passed": sorted({int(seat) for seat in (passed or ())}),
    }
