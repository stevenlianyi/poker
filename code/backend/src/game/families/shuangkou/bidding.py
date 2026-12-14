"""升级(双扣) 的亮主 / 反主 / 翻底定主（07 §1.3、§1.11）。

规则（逐条对应 07）：

- **亮主**：持级牌者可亮主，定主花色；单张或**同花色对级牌**都可以（07 §1.11
  「对子被拆时可用单张亮主」）。
- **反主**：张数更多者反（1 张 → 2 张）；同张数比花色，按 `♠ > ♥ > ♣ > ♦`（07 §1.3）。
- **亮王**：持大王或小王可亮王，本局为**无主局**、主花色为空；王亮**压过任何花色亮主**，
  花色**不可反王**；两个无主局之间以张数更多者反（1 张王 → 2 张王）。
- **无人亮主**：翻底牌定主，从底牌首张起按 `大王 / 小王 / 黑桃 / 红桃 / 梅花 / 方片`
  的优先级取第一个命中；翻出王即无主局；**翻底牌者不因此坐庄**（庄家仍按 §1.3 轮庄）。
- 1 副牌（52 张去王）不可亮王（07 §1.11「用王亮主但配置去王 → 拒绝」）。

本模块只算「谁能亮、谁压过谁、翻出什么」，坐庄归属由 `engine` 结合 `session` 决定
（`record = {level, suit|null, dealerSeat}`，03 §5.3）。
"""

from __future__ import annotations

from game.base import EngineError
from game.cards import RANK_JOKER_BIG, RANK_JOKER_SMALL, cardText, rankLabel
from game.families.shuangkou.trump import SUIT_GLYPHS, SUIT_NAMES, SUIT_ORDER, levelRank

__all__ = [
    "BID_COUNTER",
    "BID_FLIP",
    "BID_REVEAL",
    "BID_SKIP",
    "BiddingState",
    "candidates",
    "flipTrump",
]

BID_REVEAL = "reveal"
BID_COUNTER = "counter"
BID_FLIP = "flip"
BID_SKIP = "skip"

# 反主优先级：同张数时花色序号小的压过大（♠ > ♥ > ♣ > ♦，07 §1.3）
_SUIT_RANK = {suit: index for index, suit in enumerate(SUIT_ORDER)}


def _jokerName(rank: int) -> str:
    return "大王" if int(rank) == RANK_JOKER_BIG else "小王"


def candidates(hand, level: int, noTrumpEnabled: bool = True) -> list[dict]:
    """手里可用来亮主 / 反主的组合（单张级牌、对级牌、1~2 张王）。

    返回项形如 `{"suit": "S"|None, "count": 1|2, "cards": [...], "joker": bool}`。
    """
    levelValue = levelRank(int(level))
    result: list[dict] = []

    bySuit: dict[str, list] = {}
    for card in hand:
        if int(card.rank) == levelValue and not card.isJoker:
            bySuit.setdefault(card.suit, []).append(card)
    for suit in SUIT_ORDER:
        group = sorted(bySuit.get(suit, []), key=lambda card: card.deck)
        if not group:
            continue
        result.append({"suit": suit, "count": 1, "cards": group[:1], "joker": False})
        if len(group) >= 2:
            result.append({"suit": suit, "count": 2, "cards": group[:2], "joker": False})

    if noTrumpEnabled:
        jokers = sorted(
            [card for card in hand if card.isJoker],
            key=lambda card: (-int(card.rank), card.deck),
        )
        if jokers:
            result.append({"suit": None, "count": 1, "cards": jokers[:1], "joker": True})
            if len(jokers) >= 2:
                same = [card for card in jokers if card.rank == jokers[0].rank]
                pair = same[:2] if len(same) >= 2 else jokers[:2]
                result.append({"suit": None, "count": 2, "cards": pair, "joker": True})
    return result


def _label(candidate: dict, level: int) -> str:
    cards = candidate["cards"]
    if candidate["joker"]:
        names = " ".join(_jokerName(card.rank) for card in cards)
        return f"亮王（无主）{names}"
    suit = candidate["suit"]
    levelText = rankLabel(levelRank(level))
    prefix = "亮主" if candidate["count"] == 1 else "亮一对"
    return f"{prefix} {SUIT_GLYPHS.get(suit, suit)}{levelText}（{SUIT_NAMES.get(suit, suit)}）"


def beats(candidate: dict, current: dict | None, allowCounter: bool = True) -> bool:
    """`candidate` 能否反掉 `current`（07 §1.3 的反主口径）。"""
    if current is None:
        return True
    if not allowCounter:
        return False
    newNoTrump = bool(candidate["joker"])
    oldNoTrump = bool(current.get("joker"))
    if newNoTrump and not oldNoTrump:
        return True  # 王亮压过任何花色亮主
    if oldNoTrump and not newNoTrump:
        return False  # 花色不可反王
    if int(candidate["count"]) != int(current.get("count")):
        return int(candidate["count"]) > int(current.get("count"))
    if newNoTrump and oldNoTrump:
        return False  # 同张数的无主局不能互反
    return _SUIT_RANK.get(candidate["suit"], 99) < _SUIT_RANK.get(current.get("suit"), 99)


class BiddingState:
    """一局的亮主进度：`current` 是当前有效的亮主，`history` 保留全部动作。"""

    def __init__(self, level: int, decks: int, allowCounter: bool = True,
                 noTrumpEnabled: bool = True, levelAsTrump: bool = False):
        self.level = int(level)
        self.decks = int(decks)
        self.allow_counter = bool(allowCounter)
        self.no_trump_enabled = bool(noTrumpEnabled) and self.decks >= 2
        self.level_as_trump = bool(levelAsTrump)
        self.current: dict | None = None
        self.history: list[dict] = []

    # ------------------------------------------------------------ 选项

    def options(self, hand) -> list[dict]:
        """该座位当前可提交的亮主/反主动作（`legal.actions` 的来源）。"""
        result: list[dict] = []
        for candidate in candidates(hand, self.level, self.no_trump_enabled):
            if self.current is None:
                action = "reveal_trump"
            elif beats(candidate, self.current, self.allow_counter):
                action = "counter_trump"
            else:
                continue
            result.append(
                {
                    "action": action,
                    "cards": [card.id for card in candidate["cards"]],
                    "count": candidate["count"],
                    "suit": candidate["suit"],
                    "no_trump": bool(candidate["joker"]),
                    "label": _label(candidate, self.level),
                }
            )
        return result

    def skipOption(self) -> dict:
        """「不亮主」：亮主窗口里每座都必须表态，空牌即放弃（07 §1.3 无强制亮主）。

        文案必须带对象，与拱猪「不亮牌」区分（05 §4.5.2，改正 #7 / #11）；
        复用 `reveal_trump` + 空牌，不新增冻结动作 id。
        """
        return {"action": "reveal_trump", "cards": [], "label": "不亮主"}

    # ------------------------------------------------------------ 提交

    def apply(self, seat: int, cards, action: str = BID_REVEAL) -> dict:
        """记录一次亮主/反主；不合法抛 `EngineError`（`BAD_TRUMP`）。"""
        cards = list(cards or ())
        if not cards:
            return {"seat": int(seat), "mode": BID_SKIP, "suit": None, "count": 0, "cards": []}
        levelValue = levelRank(self.level)
        suits = set()
        jokerCount = 0
        for card in cards:
            if card.isJoker:
                if not self.no_trump_enabled:
                    raise EngineError("BAD_TRUMP", "本场去王，不能亮王无主")
                jokerCount += 1
                continue
            if int(card.rank) != levelValue:
                raise EngineError("BAD_TRUMP", f"{cardText(card.key)} 不是级牌，不能亮主")
            suits.add(card.suit)
        if jokerCount and len(cards) != jokerCount:
            raise EngineError("BAD_TRUMP", "王不能与级牌混着亮")
        if len(suits) > 1:
            raise EngineError("BAD_TRUMP", "亮主只能用同一花色的级牌")
        if len(cards) > 2:
            raise EngineError("BAD_TRUMP", "最多用一对（2 张）亮主")

        candidate = {
            "suit": None if jokerCount else (cards[0].suit if cards else None),
            "count": len(cards),
            "cards": cards,
            "joker": bool(jokerCount),
        }
        if self.current is not None and not beats(candidate, self.current, self.allow_counter):
            raise EngineError("BAD_TRUMP", "这次亮主压不过当前的主")
        mode = BID_REVEAL if self.current is None else BID_COUNTER
        record = {
            "seat": int(seat),
            "mode": mode,
            "action": str(action or BID_REVEAL),
            "suit": candidate["suit"],
            "count": candidate["count"],
            "joker": bool(candidate["joker"]),
            "no_trump": bool(candidate["joker"]),
            "level": self.level,
            "cards": [card.id for card in cards],
        }
        self.current = candidate
        self.history.append(record)
        return record

    # ------------------------------------------------------------ 收口

    def result(self, dealerSeat: int) -> dict:
        """亮主结束后的 `{level, suit, dealerSeat, mode}`（03 §5.3 的 TRUMP 上下文）。"""
        if self.current is None:
            return {
                "level": self.level,
                "suit": None,
                "mode": BID_FLIP,
                "no_trump": True,
                "dealerSeat": int(dealerSeat),
                "declared_by": None,
            }
        return {
            "level": self.level,
            "suit": self.current["suit"],
            "mode": BID_REVEAL if len(self.history) <= 1 else BID_COUNTER,
            "no_trump": bool(self.current["joker"]),
            "dealerSeat": int(dealerSeat),
            "declared_by": self.history[-1]["seat"],
        }


def flipTrump(bottomCards, level: int, noTrumpEnabled: bool = True) -> dict:
    """无人亮主时翻底定主（07 §1.3）。

    优先级 `大王 / 小王 / 黑桃 / 红桃 / 梅花 / 方片`：取**底牌里第一个命中的档位**，
    同档位取底牌序最靠前的那张。翻出王即无主局。
    """
    cards = list(bottomCards or ())
    order = []
    if noTrumpEnabled:
        order.append(("joker", RANK_JOKER_BIG))
        order.append(("joker", RANK_JOKER_SMALL))
    for suit in SUIT_ORDER:
        order.append(("suit", suit))
    for kind, value in order:
        for card in cards:
            if kind == "joker" and int(card.rank) == int(value):
                return {
                    "level": int(level),
                    "suit": None,
                    "mode": BID_FLIP,
                    "no_trump": True,
                    "card": card.id,
                    "label": f"翻底翻出{_jokerName(card.rank)}，本局无主",
                }
            if kind == "suit" and not card.isJoker and card.suit == value:
                return {
                    "level": int(level),
                    "suit": value,
                    "mode": BID_FLIP,
                    "no_trump": False,
                    "card": card.id,
                    "label": f"翻底翻出{SUIT_NAMES.get(value, value)}，定主 {SUIT_GLYPHS.get(value, value)}",
                }
    return {
        "level": int(level),
        "suit": None,
        "mode": BID_FLIP,
        "no_trump": True,
        "card": None,
        "label": "翻底未定出花色，本局无主",
    }
