"""掼蛋的贡牌 / 还贡 / 抗贡（07 §3.6、§3.9）。

从第 2 局起，发牌后、首引前执行：

| 项 | 规则 |
| --- | --- |
| 进贡牌 | 末游（双下时三游、末游）交出全手牌**最大的一张**，红桃级牌除外（最大是它就取次大） |
| 还贡牌 | 头游（双下时头游、二游）还一张**点数 ≤10** 的牌；手中没有 ≤10 的牌则免还 |
| 单下 | 末游 → 头游；**末游先出** |
| 双下 | 三游、末游各贡一张；**头游拿大的**，二游拿小的；**贡大牌者先出** |
| 贡牌等大 | 按顺时针分配，**上游的下家**先出（07 §3.6） |
| 抗贡 | 单下：末游持 2 张大王；双下：输方**合计** 2 张大王（定稿口径，不做开关） |

本模块只算「谁给谁什么牌、谁先出」，不动手牌；实际搬运与事件由引擎完成。
"""

from __future__ import annotations

from dataclasses import dataclass

from game.cards import RANK_JOKER_BIG, SUIT_JOKER, cardText
from game.families.guandan.patterns import isJoker, isWildCard, levelRank, powerRank
from game.families.guandan.session import teamOf

__all__ = [
    "ANTI_SAME_PLAYER",
    "ANTI_TOTAL",
    "MODE_DOUBLE",
    "MODE_NONE",
    "MODE_SINGLE",
    "TributePlan",
    "bigJokerCount",
    "planTribute",
    "returnCandidates",
    "returnMaxOf",
    "tributeCard",
]

MODE_SINGLE = "single"
MODE_DOUBLE = "double"
MODE_NONE = "none"

ANTI_TOTAL = "two_big_jokers_total"
ANTI_SAME_PLAYER = "same_player_two_big_jokers"

SEAT_COUNT = 4


@dataclass(frozen=True)
class TributePlan:
    """本局的贡牌安排（纯数据）。

    `pairs[i]` = `{from_seat, to_seat, big, card}`；`card` 是 `Card`（引擎搬运用），
    对外事件只给 `card.id`。`resisted=True` 时 `pairs` 为空、`first_lead` 为头游。
    """

    mode: str
    pairs: tuple = ()
    resisted: bool = False
    first_lead: int | None = None
    payers: tuple = ()
    receivers: tuple = ()
    reason: str = ""

    def asView(self) -> dict:
        return {
            "mode": self.mode,
            "pairs": [
                {
                    "from_seat": int(item["from_seat"]),
                    "to_seat": int(item["to_seat"]),
                    "big": bool(item.get("big")),
                }
                for item in self.pairs
            ],
            "resisted": bool(self.resisted),
            "first_lead": self.first_lead,
            "reason": self.reason,
        }


def bigJokerCount(hand) -> int:
    return sum(
        1
        for card in hand
        if card.suit == SUIT_JOKER and int(card.rank) == RANK_JOKER_BIG
    )


def tributeCard(hand, level: int):
    """进贡牌：全手牌最大的一张，**红桃级牌除外**（07 §3.6）。"""
    candidates = [card for card in hand if not isWildCard(card, level)]
    if not candidates:
        return None
    return max(candidates, key=lambda card: (powerRank(card.rank, level), card.deck))


def returnMaxOf(params: dict | None = None) -> int:
    value = (params or {}).get("return_max")
    return int(value) if value else 10


def returnCandidates(hand, level: int, returnMax: int = 10,
                     restriction: str = "any_under_10") -> list:
    """可还的牌：点数 ≤`returnMax`（默认 10），可含级牌；`no_level_card` 时排除级牌。"""
    limit = int(returnMax or 10)
    result = []
    for card in hand:
        if isJoker(card):
            continue
        if int(card.rank) > limit:
            continue
        if restriction == "no_level_card" and int(card.rank) == levelRank(level):
            continue
        result.append(card)
    return result


def planTribute(hands, ranks, level: int, antiMode: str = ANTI_TOTAL) -> TributePlan:
    """按上一局名次算出本局贡牌安排（`ranks` = 4 个座位按名次）。"""
    order = [int(seat) for seat in (ranks or [])]
    if len(order) < SEAT_COUNT:
        return TributePlan(MODE_NONE, (), False, None)
    head, second, third, last = order[:4]
    if teamOf(head) == teamOf(second):
        return _planDouble(hands, head, second, third, last, level, antiMode)
    return _planSingle(hands, head, last, level, antiMode)


def _planSingle(hands, head: int, last: int, level: int, antiMode: str) -> TributePlan:
    if _resisted([hands[last]], antiMode):
        return TributePlan(
            MODE_SINGLE, (), True, head, (last,), (head,), "two_big_jokers"
        )
    card = tributeCard(hands[last], level)
    if card is None:
        # 27 张全为红桃级牌不可能；真出现则免贡，末游先出（07 §3.10）
        return TributePlan(MODE_SINGLE, (), False, last, (last,), (head,), "no_card")
    pair = {"from_seat": last, "to_seat": head, "big": True, "card": card}
    return TributePlan(MODE_SINGLE, (pair,), False, last, (last,), (head,))


def _planDouble(hands, head, second, third, last, level, antiMode) -> TributePlan:
    payers = (third, last)
    receivers = (head, second)
    if _resisted([hands[third], hands[last]], antiMode):
        return TributePlan(
            MODE_DOUBLE, (), True, head, payers, receivers, "two_big_jokers"
        )
    entries = []
    for seat in payers:
        card = tributeCard(hands[seat], level)
        if card is not None:
            entries.append(
                {
                    "from_seat": seat,
                    "card": card,
                    "power": powerRank(card.rank, level),
                }
            )
    if len(entries) < 2:
        # 一方无牌可贡：按单下口径由能贡的一方给头游，先出权归贡牌者
        if not entries:
            return TributePlan(MODE_DOUBLE, (), False, head, payers, receivers, "no_card")
        only = entries[0]
        pair = {
            "from_seat": only["from_seat"],
            "to_seat": head,
            "big": True,
            "card": only["card"],
        }
        return TributePlan(
            MODE_DOUBLE, (pair,), False, only["from_seat"], payers, receivers, "partial"
        )

    first, other = entries[0], entries[1]
    if first["power"] == other["power"]:
        target = _clockwiseFirst(head, first["from_seat"], other["from_seat"])
        big, small = (first, other) if target == first["from_seat"] else (other, first)
        pairs = (
            {
                "from_seat": big["from_seat"],
                "to_seat": head,
                "big": True,
                "card": big["card"],
            },
            {
                "from_seat": small["from_seat"],
                "to_seat": second,
                "big": False,
                "card": small["card"],
            },
        )
        # 贡牌等大：两家同时亮牌，由上游的下家先出（07 §3.6）
        firstLead = (head + 1) % SEAT_COUNT
        return TributePlan(MODE_DOUBLE, pairs, False, firstLead, payers, receivers, "equal")

    big, small = (first, other) if first["power"] > other["power"] else (other, first)
    pairs = (
        {"from_seat": big["from_seat"], "to_seat": head, "big": True, "card": big["card"]},
        {
            "from_seat": small["from_seat"],
            "to_seat": second,
            "big": False,
            "card": small["card"],
        },
    )
    return TributePlan(MODE_DOUBLE, pairs, False, big["from_seat"], payers, receivers)


def _resisted(hands, antiMode: str) -> bool:
    """抗贡：默认「输方合计 2 张大王」；严格口径为「同一人 2 张大王」（07 §3.9）。"""
    if antiMode == ANTI_SAME_PLAYER:
        return any(bigJokerCount(hand) >= 2 for hand in hands)
    return sum(bigJokerCount(hand) for hand in hands) >= 2


def _clockwiseFirst(head: int, left: int, right: int) -> int:
    """从 `head` 出发顺时针（座位号递减）先遇到的座位。"""
    return left if (head - left) % SEAT_COUNT <= (head - right) % SEAT_COUNT else right


def describe(plan: TributePlan, level: int) -> str:
    if plan.mode == MODE_NONE:
        return "本局不进贡"
    if plan.resisted:
        return "抗贡，不进贡"
    parts = []
    for item in plan.pairs:
        parts.append(
            f"{int(item['from_seat']) + 1} 号进贡 {cardText(item['card'].key)} "
            f"给 {int(item['to_seat']) + 1} 号"
        )
    return "；".join(parts) or "本局不进贡"
