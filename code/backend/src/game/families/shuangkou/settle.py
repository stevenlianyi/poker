"""升级(双扣) 的抓分、抠底与升级结算（07 §1.7–§1.9）。

三个口径，全部是纯函数：

**抓分**：只有 5 / 10 / K 有分（5 分、10 分、10 分），闲家赢的轮才计入闲家总分，
庄家赢的轮分牌作废（07 §1.7）。

**抠底**（07 §1.8，本项目自定义）：**只有闲家赢末轮**才触发，
`抠底得分 = 底分 × 末轮领出张数 × 2`；庄家（含庄家对家）赢末轮即保底，底分作废、
也不给庄家加分。倍率固定「张数 × 2」（1 张 ×2、2 张 ×4、3 张 ×6…），
不做抄底、不做按牌型的 2 的幂。

| 底分 | 末手 | 张数 | 倍率 | 抠底 |
| --- | --- | --- | --- | --- |
| 10 | 5 张甩牌 | 5 | ×10 | 100 |
| 10 | 单张 | 1 | ×2 | 20 |
| 20 | 一对 | 2 | ×4 | 80 |
| 15 | 拖拉机 4 张 | 4 | ×8 | 120 |
| 10 | 庄家赢末轮 | — | — | 0 |

**升级**（07 §1.9，`T` = 闲家总分，含抠底；`N` = 副数）：

| 条件 | 结果 |
| --- | --- |
| `T = 0` | 庄家方 +3 级 |
| `0 < T < 40` | 庄家方 +2 级 |
| `40 ≤ T < 40N` | 庄家方 +1 级 |
| `T ≥ 40N` | 闲家上台，升级数 = `floor(T / 40) − N` |

校验（N=2）：T=80 → 0 级（仅上台）；T=120 → 1 级；T=160 → 2 级。
"""

from __future__ import annotations

from game.families.shuangkou.bottom import cardPoints, isPointCard

__all__ = [
    "PROMOTION_STEP",
    "SQUEEZE_FACTOR",
    "dealerSide",
    "promotion",
    "settleRound",
    "squeezeScore",
    "teamOf",
    "trickPoints",
]

# 每 40 分一级（07 §1.1「上台线 = 40N 与每 40 分一级自洽」）
PROMOTION_STEP = 40

# 抠底倍率系数：抠底 = 底分 × 张数 × 2（07 §1.8 定稿）
SQUEEZE_FACTOR = 2

SIDE_DEALER = "dealer"
SIDE_DEFENDER = "defender"

STAGE_KEEP = "keep"
STAGE_TAKEOVER = "takeover"


def teamOf(seat: int) -> int:
    """固定对家阵营：0/2 一队，1/3 一队（07 §1.1）。"""
    return int(seat) % 2


def dealerSide(dealerSeat: int) -> int:
    return teamOf(dealerSeat)


def trickPoints(cards) -> int:
    """一轮里 5/10/K 的分值合计（07 §1.7）。"""
    return sum(cardPoints(card) for card in cards)


def pointCardIDs(cards) -> list[str]:
    return [card.id for card in cards if isPointCard(card)]


def squeezeScore(bottomScore: int, lastLeadCount: int, lastWinnerSeat: int,
                 dealerSeat: int) -> dict:
    """抠底（07 §1.8）：仅闲家赢末轮触发，`底分 × 末手张数 × 2`。"""
    count = max(0, int(lastLeadCount))
    score = max(0, int(bottomScore))
    multiplier = count * SQUEEZE_FACTOR
    winnerIsDealerSide = teamOf(lastWinnerSeat) == dealerSide(dealerSeat)
    if winnerIsDealerSide:
        return {
            "triggered": False,
            "score": 0,
            "count": count,
            "multiplier": multiplier,
            "bottom_score": score,
            "reason": "dealer_kept_bottom",
        }
    return {
        "triggered": True,
        "score": score * multiplier,
        "count": count,
        "multiplier": multiplier,
        "bottom_score": score,
        "reason": "defenders_won_last_trick",
    }


def promotion(total: int, decks: int) -> dict:
    """升级表（07 §1.9）：返回 `{side, promote, stage, threshold}`。"""
    score = max(0, int(total))
    count = max(1, int(decks))
    threshold = PROMOTION_STEP * count
    if score <= 0:
        return {"side": SIDE_DEALER, "promote": 3, "stage": STAGE_KEEP, "threshold": threshold}
    if score < PROMOTION_STEP:
        return {"side": SIDE_DEALER, "promote": 2, "stage": STAGE_KEEP, "threshold": threshold}
    if score < threshold:
        return {"side": SIDE_DEALER, "promote": 1, "stage": STAGE_KEEP, "threshold": threshold}
    return {
        "side": SIDE_DEFENDER,
        "promote": score // PROMOTION_STEP - count,
        "stage": STAGE_TAKEOVER,
        "threshold": threshold,
    }


def settleRound(*, decks: int, dealerSeat: int, defenderPoints: int, bottomScore: int,
                lastLeadCount: int, lastWinnerSeat: int) -> dict:
    """一局的结算骨架（不含场次级状态，07 §1.9）。

    `defenderPoints` 是牌面抓分（不含抠底），`total` 是参与升级判定的 `T`。
    """
    squeeze = squeezeScore(bottomScore, lastLeadCount, lastWinnerSeat, dealerSeat)
    face = max(0, int(defenderPoints))
    total = face + int(squeeze["score"])
    result = promotion(total, decks)
    return {
        "dealer_seat": int(dealerSeat),
        "dealer_team": dealerSide(dealerSeat),
        "defender_points": face,
        "squeeze": squeeze,
        "total": total,
        "side": result["side"],
        "promote": int(result["promote"]),
        "stage": result["stage"],
        "threshold": result["threshold"],
        "last_lead_count": int(lastLeadCount),
        "last_winner_seat": int(lastWinnerSeat),
    }
