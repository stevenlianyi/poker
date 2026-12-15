"""升级(双扣) 的亮主 / 反主 / 翻底定主（07 §1.3、§1.11）。

U7（07 v0.5.0 §1.3）起亮主为**四家同时竞拍**：

- **窗口**：发牌完成后统一开放，四家同时可提交；每家只提交一次（亮主/反主或
  「不亮主」），提交后不可更改；窗口关闭后统一结算。
- **权重（低→高）**：1 张级牌=1 < 小王=2 < 大王=3 < 同花色 2 张级牌=4
  < 2 张小王=5 < 2 张大王=6。单张级牌之间不看花色/大小，花色不参与比较；
  1 小 + 1 大不构成亮主组合（07 §1.11）。
- **结算**：权重最高者胜；权重相同按**服务端收包时间**早者胜；收包时间也相同
  时按服务端收包顺序（先到者胜）回退。全部不亮主则翻底定主。
- **选项**：未提交座位拿到全部合法组合 +「不亮主」，不按当前最高过滤；
  `allow_counter=false` 变体下第一笔有效亮主生效，其余座位只能「不亮主」。
- **无人亮主**：翻底牌定主，从底牌首张起按 `大王 / 小王 / 黑桃 / 红桃 / 梅花
  / 方片` 的优先级取第一个命中；翻出王即无主局；**翻底牌者不因此坐庄**（庄家仍按
  §1.3 轮庄）。
- 1 副牌（52 张去王）不可亮王（07 §1.11「用王亮主但配置去王 → 拒绝」）。

本模块只算「谁能亮、组合权重多少、谁胜出、翻出什么」，不读时钟（收包时间由
`realtime` 层传给 `apply`）；坐庄归属由 `engine` 结合 `session` 决定。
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
    "beats",
    "candidateWeight",
    "candidates",
    "flipTrump",
    "publicBid",
]

BID_REVEAL = "reveal"
BID_COUNTER = "counter"
BID_FLIP = "flip"
BID_SKIP = "skip"

# 权重表（07 §1.3）：1 张级牌 < 小王 < 大王 < 同花色 2 张级牌 < 2 张小王 < 2 张大王
WEIGHT_SINGLE_LEVEL = 1
WEIGHT_SMALL_JOKER = 2
WEIGHT_BIG_JOKER = 3
WEIGHT_PAIR_LEVEL = 4
WEIGHT_PAIR_SMALL_JOKER = 5
WEIGHT_PAIR_BIG_JOKER = 6


def _jokerName(rank: int) -> str:
    return "大王" if int(rank) == RANK_JOKER_BIG else "小王"


def _jokerWeight(rank: int, count: int) -> int:
    big = int(rank) == RANK_JOKER_BIG
    if int(count) >= 2:
        return WEIGHT_PAIR_BIG_JOKER if big else WEIGHT_PAIR_SMALL_JOKER
    return WEIGHT_BIG_JOKER if big else WEIGHT_SMALL_JOKER


def candidateWeight(candidate: dict) -> int:
    """亮主组合权重（07 §1.3）：单张级牌=1，小王=2，大王=3，对级牌=4，小王对=5，大王对=6。"""
    if candidate.get("weight") is not None:
        return int(candidate["weight"])
    cards = list(candidate.get("cards") or ())
    count = int(candidate.get("count") or len(cards))
    if candidate.get("joker") or candidate.get("no_trump"):
        rank = candidate.get("joker_rank")
        if rank is None:
            ranks = {int(card.rank) for card in cards if getattr(card, "isJoker", False)}
            if len(ranks) != 1:
                return 0
            rank = next(iter(ranks))
        return _jokerWeight(int(rank), count)
    return WEIGHT_PAIR_LEVEL if count >= 2 else WEIGHT_SINGLE_LEVEL


def candidates(hand, level: int, noTrumpEnabled: bool = True) -> list[dict]:
    """手里可用来亮主的全部合法组合（07 §1.3）。

    返回项形如
    `{"suit": "S"|None, "count": 1|2, "cards": [...], "joker": bool, "weight": int}`；
    王对只给**同点**两张（1 小 + 1 大不构成组合，07 §1.11）。结果按权重升序排列。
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
        result.append(
            {
                "suit": suit,
                "count": 1,
                "cards": group[:1],
                "joker": False,
                "weight": WEIGHT_SINGLE_LEVEL,
            }
        )
        if len(group) >= 2:
            result.append(
                {
                    "suit": suit,
                    "count": 2,
                    "cards": group[:2],
                    "joker": False,
                    "weight": WEIGHT_PAIR_LEVEL,
                }
            )

    if noTrumpEnabled:
        jokers = [card for card in hand if card.isJoker]
        for rank in (RANK_JOKER_SMALL, RANK_JOKER_BIG):
            group = sorted(
                [card for card in jokers if int(card.rank) == int(rank)],
                key=lambda card: card.deck,
            )
            if not group:
                continue
            result.append(
                {
                    "suit": None,
                    "count": 1,
                    "cards": group[:1],
                    "joker": True,
                    "joker_rank": int(rank),
                    "weight": _jokerWeight(int(rank), 1),
                }
            )
            if len(group) >= 2:
                result.append(
                    {
                        "suit": None,
                        "count": 2,
                        "cards": group[:2],
                        "joker": True,
                        "joker_rank": int(rank),
                        "weight": _jokerWeight(int(rank), 2),
                    }
                )

    result.sort(key=lambda item: (int(item["weight"]), item["cards"][0].id))
    return result


def _label(candidate: dict, level: int) -> str:
    cards = candidate["cards"]
    if candidate["joker"]:
        names = " ".join(_jokerName(card.rank) for card in cards)
        return f"亮王（无主）{names}"
    suit = candidate["suit"]
    levelText = rankLabel(levelRank(level))
    prefix = "亮主" if int(candidate["count"]) == 1 else "亮一对"
    return f"{prefix} {SUIT_GLYPHS.get(suit, suit)}{levelText}（{SUIT_NAMES.get(suit, suit)}）"


def beats(candidate: dict, current: dict | None, allowCounter: bool = True) -> bool:
    """`candidate` 权重是否严格高于 `current`（同时竞拍按权重/收包时间统一结算）。"""
    if current is None:
        return True
    if not allowCounter:
        return False
    return candidateWeight(candidate) > candidateWeight(current)


def publicBid(record: dict) -> dict:
    """对外公开的单笔提交（04 §9.5 `event.bid_submitted` / §9.6 `bid.bids`）。"""
    return {
        "seat": int(record["seat"]),
        "action": str(record.get("action") or BID_REVEAL),
        "mode": str(record.get("mode") or BID_SKIP),
        "cards": list(record.get("cards") or ()),
        "suit": record.get("suit"),
        "count": int(record.get("count") or 0),
        "no_trump": bool(record.get("no_trump")),
        "label": str(record.get("label") or ""),
    }


class BiddingState:
    """一局的亮主窗口：记录每座一次提交，窗口关闭时统一按权重/收包时间选胜者。"""

    def __init__(self, level: int, decks: int, allowCounter: bool = True,
                 noTrumpEnabled: bool = True, levelAsTrump: bool = False,
                 seats: int = 4):
        self.level = int(level)
        self.decks = int(decks)
        self.allow_counter = bool(allowCounter)
        self.no_trump_enabled = bool(noTrumpEnabled) and self.decks >= 2
        self.level_as_trump = bool(levelAsTrump)
        self.seats = int(seats or 4)
        self.submitted: set[int] = set()
        self.history: list[dict] = []
        # 当前暂定胜者（权重最高，同权重按收包时间/收包顺序）；全部不亮主时为 None
        self.current: dict | None = None
        self._order = 0

    # ------------------------------------------------------------ 选项

    def options(self, hand, seat: int | None = None, submitted=None,
                current: dict | None = None) -> list[dict]:
        """未提交座位的全部合法亮主组合 +「不亮主」（04 §9.6 `legal`）。

        - 不按当前最高组合过滤：窗口关闭后统一按权重/收包时间结算（07 §1.3）。
        - 已提交座位返回 `[]`（提交后不再有亮主动作）。
        - `allow_counter=false` 且已有有效亮主时只能「不亮主」（07 §1.3 变体）。
        """
        submittedSet = self.submitted if submitted is None else set(submitted)
        if seat is not None and int(seat) in submittedSet:
            return []
        active = self.current if current is None else current
        result: list[dict] = []
        if active is None or self.allow_counter:
            for candidate in candidates(hand, self.level, self.no_trump_enabled):
                result.append(
                    {
                        "action": "reveal_trump" if active is None else "counter_trump",
                        "cards": [card.id for card in candidate["cards"]],
                        "count": candidate["count"],
                        "suit": candidate["suit"],
                        "no_trump": bool(candidate["joker"]),
                        "label": _label(candidate, self.level),
                    }
                )
        result.append(self.skipOption())
        return result

    def skipOption(self) -> dict:
        """「不亮主」：亮主窗口里每座都必须表态，空牌即放弃（07 §1.3 无强制亮主）。

        文案必须带对象，与拱猪「不亮牌」区分（05 §4.5.2，改正 #7 / #11）；
        复用 `reveal_trump` + 空牌，不新增冻结动作 id。
        """
        return {"action": "reveal_trump", "cards": [], "label": "不亮主"}

    # ------------------------------------------------------------ 提交

    def apply(self, seat: int, cards, action: str = BID_REVEAL,
              receivedAt: float | None = None) -> dict:
        """记录一次提交（亮主/反主/不亮主）；不合法抛 `EngineError`（`BAD_TRUMP`/`BAD_ACTION`）。

        `receivedAt` 是服务端收到该提交的时间，由上层（`RoomActor`）传入；
        本模块不读时钟。时间相同时按 `history` 的收包顺序回退。
        """
        seat = int(seat)
        if seat in self.submitted:
            raise EngineError("BAD_ACTION", "你已经提交过亮主，不能更改")
        if seat < 0 or seat >= self.seats:
            raise EngineError("NO_SEAT", "座位号不合法")

        cards = list(cards or ())
        timestamp = None if receivedAt is None else float(receivedAt)
        if not cards:
            record = self._record(
                seat=seat,
                action=str(action or BID_REVEAL),
                mode=BID_SKIP,
                suits=None,
                count=0,
                cards=[],
                joker=False,
                noTrump=False,
                weight=0,
                label="不亮主",
                timestamp=timestamp,
            )
            self._commit(record)
            return record

        if len(cards) > 2:
            raise EngineError("BAD_TRUMP", "最多用一对（2 张）亮主")
        if len({card.id for card in cards}) != len(cards):
            raise EngineError("BAD_TRUMP", "同一张牌不能重复亮主")
        jokerCards = [card for card in cards if card.isJoker]
        levelCards = [card for card in cards if not card.isJoker]
        if jokerCards and levelCards:
            raise EngineError("BAD_TRUMP", "王不能与级牌混着亮")

        if jokerCards:
            if not self.no_trump_enabled:
                raise EngineError("BAD_TRUMP", "本场去王，不能亮王无主")
            ranks = {int(card.rank) for card in jokerCards}
            if len(ranks) > 1:
                raise EngineError("BAD_TRUMP", "1 小 + 1 大不构成亮主组合")
            rank = next(iter(ranks))
            candidate = {
                "suit": None,
                "count": len(cards),
                "cards": cards,
                "joker": True,
                "joker_rank": rank,
                "weight": _jokerWeight(rank, len(cards)),
            }
        else:
            levelValue = levelRank(self.level)
            for card in levelCards:
                if int(card.rank) != levelValue:
                    raise EngineError(
                        "BAD_TRUMP", f"{cardText(card.key)} 不是级牌，不能亮主"
                    )
            suits = {card.suit for card in levelCards}
            if len(suits) > 1:
                raise EngineError("BAD_TRUMP", "亮主只能用同一花色的级牌")
            candidate = {
                "suit": next(iter(suits)),
                "count": len(cards),
                "cards": cards,
                "joker": False,
                "weight": WEIGHT_PAIR_LEVEL if len(cards) >= 2 else WEIGHT_SINGLE_LEVEL,
            }

        if not self.allow_counter and self.current is not None:
            raise EngineError("BAD_TRUMP", "本场不允许反主，第一笔有效亮主已生效")

        record = self._record(
            seat=seat,
            action=str(action or BID_REVEAL),
            mode=BID_COUNTER if self.current is not None else BID_REVEAL,
            suits=candidate["suit"],
            count=candidate["count"],
            cards=[card.id for card in cards],
            joker=bool(candidate["joker"]),
            noTrump=bool(candidate["joker"]),
            weight=int(candidate["weight"]),
            label=_label(candidate, self.level),
            timestamp=timestamp,
        )
        self._commit(record)
        return record

    def _record(self, seat: int, action: str, mode: str, suits, count: int, cards: list,
                joker: bool, noTrump: bool, weight: int, label: str,
                timestamp: float | None) -> dict:
        return {
            "seat": seat,
            "mode": mode,
            "action": action,
            "suit": suits,
            "count": count,
            "joker": joker,
            "no_trump": noTrump,
            "weight": weight,
            "level": self.level,
            "cards": cards,
            "label": label,
            "received_at": timestamp,
            "order": self._order,
        }

    def _commit(self, record: dict) -> None:
        self._order += 1
        self.history.append(record)
        self.submitted.add(int(record["seat"]))
        self.current = self._best()

    def _best(self) -> dict | None:
        best: dict | None = None
        for record in self.history:
            if record["mode"] == BID_SKIP:
                continue
            if best is None:
                best = record
                continue
            newWeight = int(record.get("weight") or 0)
            oldWeight = int(best.get("weight") or 0)
            if newWeight != oldWeight:
                if newWeight > oldWeight:
                    best = record
                continue
            newTime = record.get("received_at")
            oldTime = best.get("received_at")
            if newTime is not None and oldTime is not None and newTime != oldTime:
                if newTime < oldTime:
                    best = record
                continue
            # 收包时间相同（或未提供）→ 按服务端收包顺序早者胜
            if int(record.get("order") or 0) < int(best.get("order") or 0):
                best = record
        return best

    # ------------------------------------------------------------ 窗口状态

    def pendingSeats(self) -> list[int]:
        return [seat for seat in range(self.seats) if seat not in self.submitted]

    def isComplete(self) -> bool:
        return all(seat in self.submitted for seat in range(self.seats))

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
            "mode": self.current["mode"],
            "no_trump": bool(self.current["joker"]),
            "dealerSeat": int(dealerSeat),
            "declared_by": int(self.current["seat"]),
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
