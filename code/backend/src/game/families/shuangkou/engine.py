r"""升级(双扣) 引擎：状态机与事件（07 §1、§5.1；契约见 03 §5.3）。

```
INIT → DEAL → BID（亮主/反主）→ BOTTOM（扣底）→ PLAY → SETTLE → NEXT_ROUND / MATCH_END
PLAY 内部：LEAD（领出）→ FOLLOW（逐家跟牌/毙牌）→ 回到 LEAD 或 SETTLE
```

纯函数边界（03 §5.2）：不触库、不读环境变量、不写文件、不碰时钟；随机只来自 `seed`
（每局 `seed = 场次 seed + 局号`）。`seq`/`ts` 与落库由 `realtime` 层补。

事件名按 04 §9.5 与 plan/README 的**冻结清单**（任务书里的 `event.bid / event.counter /
event.bottom / event.settled / event.match_ended` 是简写，落地名如下）：

| 简写 | 落地事件 |
| --- | --- |
| `event.bid` / `event.counter` | `event.bid_opened` + `event.bid_submitted`×N + `event.trump_declared{mode:"reveal"\|"counter"\|"flip"}`（窗口关闭时只发一次） |
| `event.bottom` | `event.bottom_buried` + `event.bottom_revealed` |
| `event.played` | `event.played` |
| `event.trick_won` | `event.trick_settled` |
| `event.settled` | `event.round_settled` + `event.dealer_changed` |
| `event.match_ended` | `event.game_finished`（由 `RoomActor` 在 `is_finished()` 后广播） |

隐私边界：`public_state()` 是唯一对外出口——手牌明文只给本人，底牌牌面只在结算时公开
（07 §1.4「底牌对所有人保密，结算时揭晓」）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from game.base import (
    PHASE_INIT,
    PHASE_MATCH_END,
    PHASE_PLAY,
    PHASE_SETTLE,
    PHASE_VIEW,
    SUB_FOLLOW,
    SUB_LEAD,
    EngineContext,
    EngineError,
    RuleEngine,
    makeEvent,
)
from game.cards import cardText, deal, indexByID, shuffle, sortHand
from game.exposed import exposedView, lastTrickView
from game.families.shuangkou import bidding as biddingMod
from game.families.shuangkou.bidding import BID_FLIP, BiddingState, flipTrump
from game.families.shuangkou.bottom import (
    bottomScore,
    buildShuangkouDeck,
    checkBottom,
    scoreCardsOf,
)
from game.families.shuangkou.follow import (
    enumerateFollows,
    enumerateLeads,
    validateFollow,
    validateLead,
)
from game.families.shuangkou.patterns import Pattern, patternOf
from game.families.shuangkou.session import ShuangkouSession
from game.families.shuangkou.settle import SIDE_DEALER, teamOf, trickPoints
from game.families.shuangkou.settle import settleRound as settleRoundScore
from game.families.shuangkou.trick import playView, trickWinner
from game.families.shuangkou.trump import SUIT_GLYPHS, TrumpContext, suitName

__all__ = ["PHASE_BID", "PHASE_BOTTOM", "ShuangkouEngine", "ShuangkouRound"]

# 对局状态机里的两个专属阶段（07 §5.1 的 BID / BOTTOM）
PHASE_BID = "BID"
PHASE_BOTTOM = "BOTTOM"

# 对外展示的阶段名（04 §9.5 `event.phase_changed.phase`）
PHASE_VIEW_LOCAL = dict(PHASE_VIEW)
PHASE_VIEW_LOCAL[PHASE_BID] = "bid"
PHASE_VIEW_LOCAL[PHASE_BOTTOM] = "bottom"

SEAT_COUNT = 4


@dataclass
class ShuangkouRound:
    """单局状态（含手牌明文与底牌，只在引擎内流转，绝不直接下发）。"""

    round_no: int
    seed: int
    level: int
    base_dealer: int
    dealer_seat: int
    hands: list[list]
    bottom: list
    bottom_size: int
    phase: str = PHASE_BID
    bidding: BiddingState | None = None
    # 亮主窗口共享截止时间（epoch 秒；仅 turn_timeout 开启时由 RoomActor 传入，引擎不读时钟）
    bid_deadline: float | None = None
    trump: TrumpContext | None = None
    trump_suit: str | None = None
    trump_mode: str = ""
    buried: list = field(default_factory=list)
    bottom_score: int = 0
    turn: int = 0
    trick_no: int = 1
    lead_seat: int | None = None
    lead_cards: list = field(default_factory=list)
    lead_pattern: Pattern | None = None
    plays: list = field(default_factory=list)
    captured: list[list] = field(default_factory=list)
    # 本局各席已打出的牌（含已被收走的）：摊牌区与重连补齐都用它（05 §4.5.5）
    played: list[list] = field(default_factory=list)
    defender_points: int = 0
    last_winner: int | None = None
    last_lead_count: int = 0
    corrected: list = field(default_factory=list)
    # 最近一墩已结算的公开视图（04 §9.6，U3）；无已完成墩时为 None
    last_trick: dict | None = None


class ShuangkouEngine(RuleEngine):
    """升级(双扣) 引擎（4 人 2 队，庄家方 / 抓分方逐局轮换）。"""

    family_code = "shuangkou"

    def __init__(self, params: dict | None = None, seed: int = 0, seats=(),
                 game_id: int = 0):
        self.params = dict(params or {})
        self.decks = int(self.params.get("decks") or 2)
        self.players = int(self.params.get("players") or SEAT_COUNT)
        self.level_start = int(self.params.get("level_start") or 2)
        self.allow_counter = bool(self.params.get("allow_counter", True))
        self.no_trump_enabled = bool(self.params.get("no_trump_enabled", True))
        self.sweep_strict = bool(self.params.get("sweep_strict", True))
        self.max_consecutive_dealer = int(self.params.get("max_consecutive_dealer") or 0)
        self.ace_must_win = bool(self.params.get("ace_must_win", True))
        self.turn_timeout = dict(self.params.get("turn_timeout") or {"enabled": False, "seconds": 0})

        self.shape = self._checkParams()

        self.base_seed = int(seed or 0)
        self.seats = list(seats or ())
        self.game_id = int(game_id or 0)

        # 首局坐庄：07 §0.3 允许的随机点之一，只由 seed 派生
        self.session = ShuangkouSession(
            levelStart=self.level_start,
            dealerSeat=self.base_seed % SEAT_COUNT,
            seats=SEAT_COUNT,
            aceMustWin=self.ace_must_win,
        )
        self.round: ShuangkouRound | None = None
        self.phase = PHASE_INIT
        self._settlement: dict | None = None
        self._match_over = False
        self._match_end_reason: str | None = None

    # ------------------------------------------------------------ 构造

    def _checkParams(self) -> dict:
        """开局校验（07 §1.1、§5.3）：底牌算法与副数/人数，非法即拒绝开局。"""
        forced = self.params.get("bottom_count")
        shape = checkBottom(self.decks, self.players, int(forced) if forced is not None else None)
        if shape["jokers"] == 0 and self.no_trump_enabled:
            # 1 副牌去王：07 §1.11「用王亮主但配置去王 → 拒绝，改为必须亮花色」
            self.no_trump_enabled = False
        return shape

    @classmethod
    def from_snapshot(cls, ctx: EngineContext) -> "ShuangkouEngine":
        return cls(
            params=ctx.params,
            seed=ctx.seed,
            seats=ctx.seats,
            game_id=ctx.game_id,
        )

    # ------------------------------------------------------------ 开局

    def start(self) -> list[dict]:
        if self.phase != PHASE_INIT:
            raise EngineError("BAD_ACTION", "本场已经开局")
        return self._startRound()

    def nextRound(self) -> list[dict]:
        if self._settlement is None:
            raise EngineError("NOT_STARTED", "还没有打完第一局")
        if self.is_finished():
            raise EngineError("BAD_ACTION", "本场已经结束")
        return self._startRound()

    def _startRound(self) -> list[dict]:
        roundNo = self.session.round_no + 1
        seed = self.base_seed + roundNo
        cards = shuffle(buildShuangkouDeck(self.decks), seed)
        size = int(self.shape["bottom"])
        hands = deal(cards[: len(cards) - size], SEAT_COUNT, 0)
        bottom = cards[len(cards) - size:]

        baseDealer = self.session.dealer_seat % SEAT_COUNT
        level = self.session.levelOf(baseDealer)
        rnd = ShuangkouRound(
            round_no=roundNo,
            seed=seed,
            level=level,
            base_dealer=baseDealer,
            dealer_seat=baseDealer,
            hands=hands,
            bottom=bottom,
            bottom_size=size,
            bidding=BiddingState(
                level=level,
                decks=self.decks,
                allowCounter=self.allow_counter,
                noTrumpEnabled=self.no_trump_enabled,
                seats=SEAT_COUNT,
            ),
            captured=[[] for _ in range(SEAT_COUNT)],
            played=[[] for _ in range(SEAT_COUNT)],
        )
        self.round = rnd
        self.phase = PHASE_BID
        self._settlement = None
        self._match_over = False
        self._match_end_reason = None

        return [
            makeEvent(
                "event.dealt",
                {
                    "round_no": roundNo,
                    "hand_count": len(hands[0]),
                    "dealer_seat": baseDealer,
                    "first_lead_seat": baseDealer,
                    "decks": self.decks,
                    "level_no": level,
                    "bottom_count": size,
                },
                action="deal",
            ),
            makeEvent(
                "event.bid_opened",
                {
                    "seats": list(range(SEAT_COUNT)),
                    "level_no": level,
                    "deck_count": self.decks,
                    "no_trump_enabled": self.no_trump_enabled,
                    "deadline": rnd.bid_deadline,
                },
                action="bid_open",
            ),
            makeEvent(
                "event.phase_changed",
                {"phase": "bid", "turn_seat": None, "deadline": rnd.bid_deadline},
                action="phase",
            ),
        ]

    # ------------------------------------------------------------ 视图

    def is_finished(self) -> bool:
        return bool(self._match_over or self.session.passed_ace)

    def settlement(self) -> dict | None:
        return dict(self._settlement) if self._settlement else None

    def phaseView(self) -> str:
        return PHASE_VIEW_LOCAL.get(self.phase, "waiting")

    def subPhase(self) -> str | None:
        rnd = self.round
        if rnd is None:
            return None
        if self.phase == PHASE_BID:
            return "bid"
        if self.phase == PHASE_BOTTOM:
            return "bottom"
        if self.phase == PHASE_PLAY:
            return SUB_LEAD if not rnd.plays else SUB_FOLLOW
        return None

    def currentTurn(self) -> int | None:
        rnd = self.round
        if rnd is None:
            return None
        if self.phase == PHASE_BID:
            return None
        if self.phase == PHASE_BOTTOM:
            return rnd.dealer_seat
        if self.phase == PHASE_PLAY:
            return rnd.turn
        return None

    def public_state(self, viewer_seat: int | None) -> dict:
        rnd = self.round
        if rnd is None:
            return {
                "round_no": 0,
                "phase": "waiting",
                "sub_phase": None,
                "turn": None,
                "hand": [],
                "hand_count": [0] * SEAT_COUNT,
                "seats": [],
                "legal": {"actions": []},
                "trick": None,
                "last_trick": None,
                "bid": None,
                "reveal": None,
                "exposed": exposedView(played=[]),
                "level_no": self.session.currentLevel(),
                "trump_mode": None,
                "trump_suit": None,
                "teams": self.session.teams(),
                "bottom": {"count": int(self.shape["bottom"]), "buried": False},
                "score": self._scoreView(),
                "match": self.session.asDict(),
                "result": None,
                "finished": False,
            }

        viewer = viewer_seat if isinstance(viewer_seat, int) and 0 <= viewer_seat < SEAT_COUNT else None
        deltas = self._levelDeltas()
        seatsView = []
        for seat, hand in enumerate(rnd.hands):
            seatsView.append(
                {
                    "seat": seat,
                    "hand_count": len(hand),
                    "reveal": {"bright": 0, "dim": 0},
                    "bright_cards": [],
                    "round_score": int(deltas[seat]),
                    "total_score": self.session.levelOfSeat(seat),
                    "team_no": teamOf(seat),
                    "level_no": self.session.levelOfSeat(seat),
                }
            )

        return {
            "round_no": rnd.round_no,
            "phase": self.phaseView(),
            "sub_phase": self.subPhase(),
            "turn": self.currentTurn(),
            "hand": [card.id for card in sortHand(rnd.hands[viewer])] if viewer is not None else [],
            "hand_count": [len(hand) for hand in rnd.hands],
            "seats": seatsView,
            "legal": self.legal_actions(viewer) if viewer is not None else {"actions": []},
            "trick": self._trickView(),
            "last_trick": rnd.last_trick,
            "bid": self._bidView(),
            "reveal": None,
            "exposed": self._exposedView(),
            "level_no": rnd.level,
            "trump_mode": rnd.trump_mode or None,
            "trump_suit": rnd.trump_suit,
            "trump": rnd.trump.describe() if rnd.trump else None,
            "teams": self.session.teams(),
            "bottom": {
                "count": rnd.bottom_size,
                "buried": bool(rnd.buried),
                "score": rnd.bottom_score if self._settlement else None,
            },
            "score": self._scoreView(),
            "match": self.session.asDict(),
            "result": self._resultView(),
            "finished": self.is_finished(),
        }

    def _bidView(self) -> dict | None:
        """亮主窗口快照（04 §9.6，U7）：仅 BID 阶段非空。"""
        rnd = self.round
        if rnd is None or self.phase != PHASE_BID or rnd.bidding is None:
            return None
        bidding = rnd.bidding
        return {
            "open": True,
            "seats": list(range(SEAT_COUNT)),
            "submitted": sorted(bidding.submitted),
            "pending": bidding.pendingSeats(),
            "bids": [biddingMod.publicBid(record) for record in bidding.history],
            "deadline": rnd.bid_deadline,
        }

    def setBidDeadline(self, deadline: float | None) -> None:
        """由 RoomActor 在亮主窗口开启时传入共享 deadline（引擎不读时钟）。"""
        rnd = self.round
        if rnd is None or self.phase != PHASE_BID:
            return
        rnd.bid_deadline = None if deadline is None else float(deadline)

    def _exposedView(self) -> dict:
        """按席位摊开的已公开牌面（05 §4.5.5）：已打出 / 已收，5·10·K 分牌带收到者。"""
        rnd = self.round
        if rnd is None:
            return exposedView(played=[])
        scoreCards = [
            {**item, "seat": seat}
            for seat, cards in enumerate(rnd.captured)
            for item in scoreCardsOf(cards)
        ]
        return exposedView(
            played=[[card.id for card in cards] for cards in rnd.played],
            captured=[[card.id for card in cards] for cards in rnd.captured],
            scoreCards=scoreCards,
        )

    def _levelDeltas(self) -> list[int]:
        if not self._settlement:
            return [0] * SEAT_COUNT
        deltas = self._settlement.get("score_delta") or []
        return [int(deltas[seat]) if seat < len(deltas) else 0 for seat in range(SEAT_COUNT)]

    def _scoreView(self) -> dict:
        rnd = self.round
        dealerSeat = rnd.dealer_seat if rnd else self.session.dealer_seat
        return {
            "dealer_seat": dealerSeat,
            "dealer_team": teamOf(dealerSeat),
            "level_no": rnd.level if rnd else self.session.currentLevel(),
            "trump_suit": rnd.trump_suit if rnd else None,
            "trump_mode": (rnd.trump_mode or None) if rnd else None,
            "defender_points": rnd.defender_points if rnd else 0,
            "bottom_score": (rnd.bottom_score if self._settlement else None) if rnd else None,
            "squeeze": (self._settlement or {}).get("detail", {}).get("squeeze") if self._settlement else None,
            "total": (self._settlement or {}).get("detail", {}).get("total") if self._settlement else None,
            "threshold": 40 * self.decks,
            "turn_timeout": {
                "enabled": bool(self.turn_timeout.get("enabled")),
                "seconds": int(self.turn_timeout.get("seconds") or 0),
            },
        }

    def _trickView(self) -> dict:
        rnd = self.round
        if rnd is None:
            return {}
        return {
            "trick_no": rnd.trick_no,
            "lead_seat": rnd.lead_seat,
            "lead_cards": [card.id for card in rnd.lead_cards],
            "plays": [
                {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                for play in rnd.plays
            ],
            "points": trickPoints([card for play in rnd.plays for card in play["cards"]]),
        }

    def _resultView(self) -> dict | None:
        if not self._settlement:
            return None
        return {
            "round_no": self._settlement.get("round_no"),
            "score_unit": self._settlement.get("score_unit"),
            "score_delta": self._settlement.get("score_delta"),
            "winner_team_no": self._settlement.get("winner_team_no"),
            "winner_seat": self._settlement.get("winner_seat"),
            "summary": self._settlement.get("summary"),
            "match_over": self._settlement.get("match_over"),
            "match_end_reason": self._settlement.get("match_end_reason"),
            "detail": self._settlement.get("detail"),
        }

    # ------------------------------------------------------------ 合法动作

    def legal_actions(self, seat: int) -> dict:
        rnd = self.round
        if rnd is None or seat is None or not (0 <= int(seat) < SEAT_COUNT):
            return {"actions": []}
        seat = int(seat)
        hand = rnd.hands[seat]

        if self.phase == PHASE_BID:
            if rnd.bidding is None:
                return {"actions": []}
            if seat in rnd.bidding.submitted:
                return {"actions": []}
            return {
                "actions": rnd.bidding.options(
                    hand, seat, rnd.bidding.submitted, rnd.bidding.current
                )
            }

        if self.phase == PHASE_BOTTOM:
            if seat != rnd.dealer_seat:
                return {"actions": []}
            return {
                "actions": [
                    {
                        "action": "bury_bottom",
                        "cards": [],
                        "count": rnd.bottom_size,
                        "label": f"扣底（选 {rnd.bottom_size} 张）",
                    }
                ]
            }

        if self.phase != PHASE_PLAY or seat != rnd.turn:
            return {"actions": []}
        if not rnd.plays:
            others = [hand for index, hand in enumerate(rnd.hands) if index != seat]
            options = enumerateLeads(hand, rnd.trump, otherHands=others)
        else:
            options = enumerateFollows(hand, self._leadDict(), rnd.trump)
        actions: list[dict] = []
        for option in options:
            item = {
                "action": "play",
                "cards": [card.id for card in option["cards"]],
                "kind": option.get("kind"),
                "label": option.get("label", ""),
            }
            if option.get("count") is not None:
                item["count"] = int(option["count"])
            if option.get("open"):
                item["open"] = True
            actions.append(item)
        if actions and not any(item.get("open") for item in actions):
            # 候选枚举有上限且只给代表组合：只要存在可出候选，就再给一条不带
            # count 的任选动作，让玩家提交「合法但未枚举」的组合时由服务端判定
            # （用户口径 2026-12-19：选出的牌能大过上家就应允许出）。
            actions.append({"action": "play", "cards": [], "open": True, "label": "出牌"})
        return {"actions": actions}

    def _leadDict(self) -> dict:
        rnd = self.round
        return {"cards": list(rnd.lead_cards), "pattern": rnd.lead_pattern}

    # ------------------------------------------------------------ 推进

    def apply(self, seat: int, action: dict, receivedAt: float | None = None,
              received_at: float | None = None) -> list[dict]:
        """执行动作；亮主阶段可带服务端收包时间（`receivedAt`，由 RoomActor 传入）。"""
        if self.round is None:
            raise EngineError("NOT_STARTED", "本局还没有发牌")
        if seat is None or not (0 <= int(seat) < SEAT_COUNT):
            raise EngineError("NO_SEAT", "观战者不能操作牌局")
        seat = int(seat)
        actionID = str((action or {}).get("action") or "")
        timestamp = receivedAt if receivedAt is not None else received_at
        if actionID in ("reveal_trump", "counter_trump"):
            return self._applyBid(seat, action or {}, timestamp)
        if actionID == "bury_bottom":
            return self._applyBury(seat, action or {})
        if actionID == "play":
            return self._applyPlay(seat, action or {})
        if actionID == "pass":
            raise EngineError("PASS_NOT_ALLOWED", "升级(双扣)没有「过」，每轮四家必须出牌")
        raise EngineError("BAD_ACTION", f"不支持的动作：{actionID or '(空)'}")

    # ------------------------------------------------------------ 亮主

    def _applyBid(self, seat: int, action: dict, receivedAt: float | None = None) -> list[dict]:
        rnd = self.round
        if self.phase != PHASE_BID:
            raise EngineError("BAD_TRUMP", "现在不是亮主阶段")
        if rnd.bidding is None:
            raise EngineError("BAD_TRUMP", "现在不是亮主阶段")
        if seat in rnd.bidding.submitted:
            raise EngineError("BAD_ACTION", "你已经提交过亮主，不能更改")
        handMap = indexByID(rnd.hands[seat])
        cardIDs = [str(item) for item in (action.get("cards") or [])]
        missing = [cardID for cardID in cardIDs if cardID not in handMap]
        if missing:
            raise EngineError("NOT_IN_HAND", f"{cardText(missing[0])} 不在你的手牌中")
        cards = [handMap[cardID] for cardID in cardIDs]

        actionID = str(action.get("action") or "reveal_trump")
        record = rnd.bidding.apply(seat, cards, actionID, receivedAt=receivedAt)
        events: list[dict] = [
            makeEvent(
                "event.bid_submitted",
                {
                    "seat": seat,
                    "action": actionID,
                    "mode": record["mode"],
                    "cards": record["cards"],
                    "suit": record["suit"],
                    "count": record["count"],
                    "no_trump": bool(record["no_trump"]),
                    "label": record["label"],
                    "submitted_seats": sorted(rnd.bidding.submitted),
                    "pending_seats": rnd.bidding.pendingSeats(),
                },
                seat=seat,
                action=actionID,
                cards=record["cards"],
            )
        ]
        autoReason = str(
            action.get("auto_reason") or action.get("autoReason") or ""
        )
        if not autoReason and action.get("auto"):
            autoReason = "turn_timeout"
        if autoReason:
            events.append(
                makeEvent(
                    "event.auto_action",
                    {
                        "seat": seat,
                        "action": actionID,
                        "cards": record["cards"],
                        "reason": autoReason,
                    },
                    seat=seat,
                    action=actionID,
                    cards=record["cards"],
                )
            )
        if rnd.bidding.isComplete():
            events.extend(self._closeBid())
        return events

    def _bidLabel(self, record: dict) -> str:
        if record["no_trump"]:
            return "亮王，本局无主"
        suit = record["suit"]
        return f"亮主 {SUIT_GLYPHS.get(suit, suit)}（{suitName(suit)}）"

    def autoSkipPendingBids(self, receivedAt: float | None = None,
                            reason: str = "turn_timeout") -> list[dict]:
        """亮主窗口到点：未提交座位统一按「不亮主」自动提交并到达关窗（07 §0.5/§1.3）。"""
        rnd = self.round
        if rnd is None or self.phase != PHASE_BID or rnd.bidding is None:
            return []
        events: list[dict] = []
        for seat in list(rnd.bidding.pendingSeats()):
            if self.phase != PHASE_BID:
                break
            events.extend(
                self._applyBid(
                    seat,
                    {
                        "action": "reveal_trump",
                        "cards": [],
                        "auto_reason": str(reason or "turn_timeout"),
                    },
                    receivedAt,
                )
            )
        return events

    def _closeBid(self) -> list[dict]:
        """亮主收口：按权重/服务端收包时间选胜者；无人亮主 → 翻底定主（07 §1.3）。"""
        rnd = self.round
        events: list[dict] = []
        declared = rnd.bidding.current
        if declared is None:
            flip = flipTrump(rnd.bottom, rnd.level, self.no_trump_enabled)
            suit = flip["suit"]
            dealerSeat = rnd.base_dealer  # 无人亮主：首局按种子兜底；后续局用轮庄庄家
            events.append(
                makeEvent(
                    "event.trump_declared",
                    {
                        "seat": None,
                        "mode": BID_FLIP,
                        "suit": suit,
                        "no_trump": bool(flip["no_trump"]),
                        "cards": [flip["card"]] if flip["card"] else [],
                        "level_no": rnd.level,
                        "label": flip["label"],
                    },
                    action="flip_trump",
                    cards=[flip["card"]] if flip["card"] else [],
                )
            )
        else:
            suit = declared["suit"]
            # 仅首局由最终亮主胜者坐庄；第 2 局起沿用 session 轮庄庄家（07 §1.3）
            dealerSeat = (
                int(declared["seat"]) if int(rnd.round_no) == 1 else rnd.base_dealer
            )
            events.append(
                makeEvent(
                    "event.trump_declared",
                    {
                        "seat": int(declared["seat"]),
                        "mode": declared["mode"],
                        "suit": suit,
                        "no_trump": bool(declared["no_trump"]),
                        "cards": list(declared["cards"]),
                        "level_no": rnd.level,
                        "label": str(declared.get("label") or self._bidLabel(declared)),
                    },
                    seat=int(declared["seat"]),
                    action=str(declared.get("action") or "reveal_trump"),
                    cards=declared["cards"],
                )
            )

        rnd.trump = TrumpContext(rnd.level, suit, decks=self.decks)
        rnd.trump_suit = rnd.trump.suit
        rnd.trump_mode = rnd.trump.mode
        rnd.dealer_seat = dealerSeat
        # 当前局庄家即时反映到 session（后续结算/轮庄仍以本局实际庄家为基准）
        self.session.dealer_seat = dealerSeat
        rnd.turn = dealerSeat
        rnd.bid_deadline = None
        # 底牌归庄家：庄家先收进手牌，再从中选等量 B 张扣回（07 §1.4 第 2 条）
        rnd.hands[dealerSeat] = list(rnd.hands[dealerSeat]) + list(rnd.bottom)
        self.phase = PHASE_BOTTOM

        events.extend(
            [
                makeEvent(
                    "event.dealer_changed",
                    {
                        "dealer_seat": dealerSeat,
                        "team_no": teamOf(dealerSeat),
                        "level_no": rnd.level,
                    },
                    seat=dealerSeat,
                    action="dealer",
                ),
                makeEvent(
                    "event.phase_changed",
                    {"phase": "bottom", "turn_seat": dealerSeat, "deadline": None},
                    action="phase",
                ),
                self._turnEvent(),
            ]
        )
        return events

    # ------------------------------------------------------------ 扣底

    def _applyBury(self, seat: int, action: dict) -> list[dict]:
        rnd = self.round
        if self.phase != PHASE_BOTTOM:
            raise EngineError("BAD_BURY", "现在不是扣底阶段")
        if seat != rnd.dealer_seat:
            raise EngineError("NOT_YOUR_TURN", "只有庄家可以扣底")
        handMap = indexByID(rnd.hands[seat])
        cardIDs = [str(item) for item in (action.get("cards") or [])]
        if len(cardIDs) != rnd.bottom_size:
            raise EngineError("BAD_BURY", f"必须扣回 {rnd.bottom_size} 张底牌")
        if len(set(cardIDs)) != len(cardIDs):
            raise EngineError("BAD_BURY", "同一张牌不能扣两次")
        missing = [cardID for cardID in cardIDs if cardID not in handMap]
        if missing:
            raise EngineError("NOT_IN_HAND", f"{cardText(missing[0])} 不在你的手牌中")
        cards = [handMap[cardID] for cardID in cardIDs]

        hand = rnd.hands[seat]
        for card in cards:
            hand.remove(card)
        rnd.buried = list(cards)
        rnd.bottom_score = bottomScore(cards)
        rnd.turn = seat
        rnd.trick_no = 1
        self.phase = PHASE_PLAY

        return [
            makeEvent(
                "event.bottom_buried",
                {
                    "seat": seat,
                    "count": len(cards),
                    # 底分结算才公开（04 §9.5）
                    "bottom_score": None,
                },
                seat=seat,
                action="bury_bottom",
                cards=cardIDs,
            ),
            makeEvent(
                "event.phase_changed",
                {"phase": "play", "turn_seat": seat, "deadline": None},
                action="phase",
            ),
            self._turnEvent(),
        ]

    # ------------------------------------------------------------ 出牌

    def _applyPlay(self, seat: int, action: dict) -> list[dict]:
        rnd = self.round
        if self.phase != PHASE_PLAY:
            raise EngineError("BAD_ACTION", "本局不在出牌阶段")
        if seat != rnd.turn:
            raise EngineError("NOT_YOUR_TURN", "还没轮到你出牌")

        hand = rnd.hands[seat]
        handMap = indexByID(hand)
        cardIDs = [str(item) for item in (action.get("cards") or [])]
        if not cardIDs:
            raise EngineError("WRONG_CARD_COUNT", "没有选择要出的牌")
        missing = [cardID for cardID in cardIDs if cardID not in handMap]
        if missing:
            raise EngineError("NOT_IN_HAND", f"{cardText(missing[0])} 不在你的手牌中")
        cards = [handMap[cardID] for cardID in cardIDs]

        corrected = False
        note = ""
        if not rnd.plays:
            others = [item for index, item in enumerate(rnd.hands) if index != seat]
            result = validateLead(hand, cards, rnd.trump, others, self.sweep_strict)
            cards = result["cards"]
            corrected = bool(result["corrected"])
            note = result["reason"]
            if corrected:
                rnd.corrected.append(
                    {"seat": seat, "cards": cardIDs, "forced": [card.id for card in cards]}
                )
        else:
            validateFollow(hand, cards, self._leadDict(), rnd.trump)

        for card in cards:
            hand.remove(card)
        pattern = patternOf(cards, rnd.trump)
        if not rnd.plays:
            rnd.lead_seat = seat
            rnd.lead_cards = list(cards)
            rnd.lead_pattern = pattern
        rnd.plays.append({"seat": seat, "cards": list(cards), "pattern": pattern})
        rnd.played[seat].extend(cards)

        events = [
            makeEvent(
                "event.played",
                {
                    "seat": seat,
                    "cards": [card.id for card in cards],
                    "pattern": playView(cards, rnd.trump),
                    "declared_wild": [],
                    "hand_count": len(hand),
                    "corrected": corrected,
                    "note": note,
                },
                seat=seat,
                action="play",
                cards=[card.id for card in cards],
            )
        ]

        if len(rnd.plays) >= SEAT_COUNT:
            events.extend(self._resolveTrick())
        else:
            rnd.turn = (seat + 1) % SEAT_COUNT
            events.append(self._turnEvent())
        return events

    def _turnEvent(self) -> dict:
        rnd = self.round
        seat = self.currentTurn()
        return makeEvent(
            "event.turn_changed",
            {
                "seat": seat,
                "phase": self.phaseView(),
                "sub_phase": self.subPhase(),
                "deadline": None,
            },
            seat=seat,
            action="turn",
        )

    def _resolveTrick(self) -> list[dict]:
        rnd = self.round
        lead = {"cards": rnd.lead_cards, "pattern": rnd.lead_pattern}
        winnerIndex = trickWinner(lead, rnd.plays, rnd.trump)
        winnerSeat = rnd.plays[winnerIndex]["seat"]
        trickCards = [card for play in rnd.plays for card in play["cards"]]
        points = trickPoints(trickCards)
        rnd.last_trick = lastTrickView(
            trickNo=rnd.trick_no,
            leadSeat=rnd.lead_seat,
            winnerSeat=winnerSeat,
            winnerTeamNo=teamOf(winnerSeat),
            points=points,
            plays=[
                {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                for play in rnd.plays
            ],
        )
        rnd.captured[winnerSeat].extend(trickCards)
        if teamOf(winnerSeat) != teamOf(rnd.dealer_seat):
            rnd.defender_points += points
        rnd.last_winner = winnerSeat
        rnd.last_lead_count = len(rnd.lead_cards)

        events = [
            makeEvent(
                "event.trick_settled",
                {
                    "trick_no": rnd.trick_no,
                    "lead_seat": rnd.lead_seat,
                    "winner_seat": winnerSeat,
                    "winner_team_no": teamOf(winnerSeat),
                    "points": points,
                    "defender_points": rnd.defender_points,
                    "cards": [
                        {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                        for play in rnd.plays
                    ],
                },
                seat=winnerSeat,
                action="trick_settle",
                cards=[card.id for card in trickCards],
            )
        ]

        rnd.plays = []
        rnd.lead_cards = []
        rnd.lead_pattern = None
        rnd.lead_seat = winnerSeat
        rnd.turn = winnerSeat
        rnd.trick_no += 1

        if all(not hand for hand in rnd.hands):
            events.extend(self._settleRound())
        else:
            events.append(self._turnEvent())
        return events

    # ------------------------------------------------------------ 结算

    def _settleRound(self) -> list[dict]:
        rnd = self.round
        dealerSeat = rnd.dealer_seat
        result = settleRoundScore(
            decks=self.decks,
            dealerSeat=dealerSeat,
            defenderPoints=rnd.defender_points,
            bottomScore=rnd.bottom_score,
            lastLeadCount=rnd.last_lead_count,
            lastWinnerSeat=rnd.last_winner if rnd.last_winner is not None else dealerSeat,
        )
        record = self.session.applyRound(
            {
                "dealer_seat": dealerSeat,
                "side": result["side"],
                "promote": result["promote"],
            }
        )
        winTeam = int(record["win_team"])
        deltas = [result["promote"] if teamOf(seat) == winTeam else 0 for seat in range(SEAT_COUNT)]
        over = self.session.passed_ace
        self._match_over = over
        self._match_end_reason = self.session.match_end_reason
        self.phase = PHASE_MATCH_END if over else PHASE_SETTLE

        detail = {
            "round_no": rnd.round_no,
            "dealer_seat": dealerSeat,
            "dealer_team": teamOf(dealerSeat),
            "next_dealer_seat": record["next_dealer_seat"],
            "level_no": rnd.level,
            "trump_suit": rnd.trump_suit,
            "trump_mode": rnd.trump_mode,
            "no_trump": bool(rnd.trump.no_trump) if rnd.trump else False,
            "level_as_trump": bool(rnd.trump.level_as_trump) if rnd.trump else False,
            "defender_points": result["defender_points"],
            "squeeze": result["squeeze"],
            "total": result["total"],
            "side": result["side"],
            "promote": result["promote"],
            "stage": result["stage"],
            "threshold": result["threshold"],
            "bottom": {
                "count": len(rnd.buried),
                "score": rnd.bottom_score,
                "cards": [card.id for card in rnd.buried],
            },
            "levels": list(self.session.levels),
            "teams": self.session.teams(),
            "totals": list(self.session.totals),
            "ranking": self.session.ranking(),
            "corrected": list(rnd.corrected),
            "defender_points_face": rnd.defender_points,
            "last_trick": {
                "winner_seat": rnd.last_winner,
                "lead_count": rnd.last_lead_count,
            },
        }
        winnerSeat = dealerSeat if result["side"] == SIDE_DEALER else record["next_dealer_seat"]

        settlement = {
            "round_no": rnd.round_no,
            "score_unit": "level",
            "score_delta": deltas,
            "winner_team_no": winTeam,
            "winner_seat": winnerSeat,
            "detail": detail,
            "summary": self._summaryOf(result, record, rnd),
            "match_over": bool(over),
            "match_end_reason": self._match_end_reason,
        }
        self._settlement = settlement

        events = [
            makeEvent(
                "event.bottom_revealed",
                {
                    "cards": [card.id for card in rnd.buried],
                    "bottom_score": rnd.bottom_score,
                    "defenders_score": rnd.defender_points,
                    "multiplier": result["squeeze"]["multiplier"],
                    "squeeze_score": result["squeeze"]["score"],
                    "squeeze_count": result["squeeze"]["count"],
                    "squeeze_triggered": bool(result["squeeze"]["triggered"]),
                },
                action="bottom_reveal",
                cards=[card.id for card in rnd.buried],
            ),
            makeEvent(
                "event.round_settled",
                {
                    "round_no": settlement["round_no"],
                    "score_unit": settlement["score_unit"],
                    "score_delta": settlement["score_delta"],
                    "winner_team_no": settlement["winner_team_no"],
                    "winner_seat": settlement["winner_seat"],
                    "detail": detail,
                    "summary": settlement["summary"],
                    "match_over": settlement["match_over"],
                    "match_end_reason": settlement["match_end_reason"],
                },
                action="round_settle",
            ),
            makeEvent(
                "event.dealer_changed",
                {
                    "dealer_seat": record["next_dealer_seat"],
                    "team_no": teamOf(record["next_dealer_seat"]),
                    "level_no": self.session.levelOf(teamOf(record["next_dealer_seat"])),
                },
                seat=record["next_dealer_seat"],
                action="dealer",
            ),
        ]
        if over:
            events.append(
                makeEvent(
                    "event.phase_changed",
                    {"phase": "finished", "turn_seat": None, "deadline": None},
                    action="phase",
                )
            )
        return events

    def _summaryOf(self, result: dict, record: dict, rnd: ShuangkouRound) -> str:
        squeeze = result["squeeze"]
        parts = [
            f"第 {rnd.round_no} 局（打 {rnd.level}，"
            f"{'无主' if rnd.trump and rnd.trump.no_trump else suitName(rnd.trump_suit) or '无主'}）"
        ]
        parts.append(f"闲家抓分 {result['defender_points']}")
        if squeeze["triggered"]:
            parts.append(
                f"抠底 {squeeze['score']}（底分 {squeeze['bottom_score']} × "
                f"{squeeze['count']} 张 × 2）"
            )
        else:
            parts.append("庄家保底，抠底 0")
        parts.append(f"合计 {result['total']}")
        if result["side"] == SIDE_DEALER:
            parts.append(f"庄家方升 {result['promote']} 级")
        elif result["promote"] > 0:
            parts.append(f"闲家上台并升 {result['promote']} 级")
        else:
            parts.append("闲家上台，不升级")
        if record["passed_ace"]:
            parts.append("已过 A，本场结束")
        else:
            parts.append(f"下一局庄家座位 {record['next_dealer_seat'] + 1}")
        return "，".join(parts)

    # ------------------------------------------------------------ 重放

    def to_state(self) -> dict:
        """完整内部状态（含手牌与底牌明文）：只给回放/排障，绝不下发。"""
        rnd = self.round
        state: dict = {
            "family": self.family_code,
            "params": dict(self.params),
            "seed": self.base_seed,
            "phase": self.phase,
            "session": self.session.asDict(),
            "settlement": self._settlement,
            "match_over": self._match_over,
            "match_end_reason": self._match_end_reason,
        }
        if rnd is not None:
            state["round"] = {
                "round_no": rnd.round_no,
                "seed": rnd.seed,
                "level": rnd.level,
                "base_dealer": rnd.base_dealer,
                "dealer_seat": rnd.dealer_seat,
                "hands": {
                    str(seat): [card.id for card in hand] for seat, hand in enumerate(rnd.hands)
                },
                "bottom": [card.id for card in rnd.bottom],
                "buried": [card.id for card in rnd.buried],
                "bottom_score": rnd.bottom_score,
                "trump": rnd.trump.describe() if rnd.trump else None,
                "trump_suit": rnd.trump_suit,
                "trump_mode": rnd.trump_mode,
                "bid_deadline": rnd.bid_deadline,
                "submitted": sorted(rnd.bidding.submitted) if rnd.bidding else [],
                "pending": rnd.bidding.pendingSeats() if rnd.bidding else [],
                "bids": list(rnd.bidding.history) if rnd.bidding else [],
                "turn": rnd.turn,
                "trick_no": rnd.trick_no,
                "lead_seat": rnd.lead_seat,
                "lead_cards": [card.id for card in rnd.lead_cards],
                "plays": [
                    {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                    for play in rnd.plays
                ],
                "captured": {
                    str(seat): [card.id for card in cards]
                    for seat, cards in enumerate(rnd.captured)
                },
                "played": {
                    str(seat): [card.id for card in cards]
                    for seat, cards in enumerate(rnd.played)
                },
                "defender_points": rnd.defender_points,
                "last_winner": rnd.last_winner,
                "last_lead_count": rnd.last_lead_count,
                "corrected": list(rnd.corrected),
                "last_trick": rnd.last_trick,
            }
        return state
