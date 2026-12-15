"""拱猪 引擎：状态机与事件（07 §2、§5.1；契约见 03 §5.3）。

```
INIT → DEAL → REVEAL → PLAY → SETTLE → NEXT_ROUND / MATCH_END
PLAY 内部：LEAD（领出）→ FOLLOW（逐家跟牌）→ 回到 LEAD 或 SETTLE
```

纯函数边界（03 §5.2）：不触库、不读环境变量、不写文件、不碰时钟；随机只来自 `seed`
（每局 `seed = 场次 seed + 局号`，03 §5.3）。`seq`/`ts` 与落库由 `realtime` 补。

隐私边界（07 §2.5.1）：`public_state()` 是唯一对外出口——手牌明文只给本人，
明亮牌公开牌面，暗亮只给张数。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from game.base import (
    PHASE_INIT,
    PHASE_MATCH_END,
    PHASE_PLAY,
    PHASE_REVEAL,
    PHASE_SETTLE,
    PHASE_VIEW,
    SUB_FOLLOW,
    SUB_LEAD,
    EngineContext,
    EngineError,
    RuleEngine,
    makeEvent,
)
from game.cards import RANK_TWO, SUIT_CLUB, Card, buildDeck, cardText, deal, indexByID, shuffle, sortHand
from game.exposed import exposedView, lastTrickView
from game.families.gongzhu.compare import isPair, trickWinner
from game.families.gongzhu.reveal import (
    REVEAL_BRIGHT,
    REVEAL_DIM,
    REVEAL_NONE,
    applyReveal,
    countStates,
    forcedCard,
    initialStates,
    isHeart,
    isPig,
    isSheep,
    isTransformer,
    pendingRevealableIDs,
    stateOf,
    validateReveal,
)
from game.families.gongzhu.score import heartPoints, scoreCardsOf, settleRound
from game.families.gongzhu.session import MatchSession, roundWinnerSeat
from game.families.gongzhu.validate import enumerateFollows, enumerateLeads, validatePlay

__all__ = ["GongzhuEngine", "GongzhuRound"]

SEAT_COUNT = 4
SUPPORTED_RATE_MODES = ("standard",)
SUPPORTED_TEAM_MODES = ("solo",)


@dataclass
class GongzhuRound:
    """单局状态（含手牌明文，只在引擎内流转，绝不直接下发）。"""

    round_no: int
    seed: int
    hands: list[list[Card]]
    states: dict[str, str]
    first_lead_seat: int
    must_lead_club2: bool
    phase: str = PHASE_REVEAL
    turn: int = 0
    trick_no: int = 1
    lead_seat: int | None = None
    lead_cards: list[Card] = field(default_factory=list)
    plays: list[dict] = field(default_factory=list)
    captured: list[list[Card]] = field(default_factory=list)
    # 本局各席已打出的牌（含已被收走的）：摊牌区与重连补齐都用它（05 §4.5.5）
    played: list[list[Card]] = field(default_factory=list)
    suit_opened: set[str] = field(default_factory=set)
    reveal_open: bool = True
    # 各家亮出的牌（牌面可能已经打出去，因此单独记一份，结算明细与快照都读它）
    reveal_by_seat: list[set[str]] = field(
        default_factory=lambda: [set() for _ in range(SEAT_COUNT)]
    )
    # 已显式「不亮牌」的座位（07 §2.5，I2）：按座位整局生效，只记表态、不改牌的三态
    reveal_skipped: set[int] = field(default_factory=set)
    # 最近一墩已结算的公开视图（04 §9.6，U3）；无已完成墩时为 None
    last_trick: dict | None = None


class GongzhuEngine(RuleEngine):
    """拱猪引擎（一副 / 两副，4 人各自为战）。"""

    family_code = "gongzhu"

    def __init__(self, params: dict | None = None, seed: int = 0, seats=(),
                 game_id: int = 0):
        self.params = dict(params or {})
        self.decks = int(self.params.get("decks") or 1)
        self.players = int(self.params.get("players") or SEAT_COUNT)
        self.allow_dim_reveal = bool(self.params.get("allow_dim_reveal", True))
        self.allow_no_reveal = bool(self.params.get("allow_no_reveal", True))
        self.target_score = int(self.params.get("target_score") or 0)
        self.round_limit = int(self.params.get("round_limit") or 0)
        self.team_mode = str(self.params.get("team_mode") or "solo")
        self.reveal_rate_mode = str(self.params.get("reveal_rate_mode") or "standard")
        self.color_restricted_discard = bool(self.params.get("color_restricted_discard", False))

        self._checkParams()

        self.base_seed = int(seed or 0)
        self.seats = list(seats or ())
        self.game_id = int(game_id or 0)

        self.session = MatchSession(self.target_score, self.round_limit, SEAT_COUNT)
        self.round: GongzhuRound | None = None
        self.phase = PHASE_INIT
        self._settlement: dict | None = None
        self._match_over = False
        self._match_end_reason: str | None = None
        # 上一局各家得猪张数（07 §2.4：后续每局由上局得猪者先出）
        self._last_pig_counts = [0] * SEAT_COUNT

    # ------------------------------------------------------------ 构造

    def _checkParams(self) -> None:
        """一期支持的参数子集；超出范围直接拒绝开局，不静默套用别的倍率。"""
        if self.decks not in (1, 2):
            raise EngineError("RULE_DECKS_INVALID", "拱猪只支持一副或两副牌")
        if self.players != SEAT_COUNT:
            raise EngineError("RULE_PLAYERS_INVALID", "拱猪固定 4 人")
        if self.reveal_rate_mode not in SUPPORTED_RATE_MODES:
            raise EngineError("RULE_ENGINE_NOT_READY", "本引擎一期只支持 standard 亮牌倍率口径")
        if self.team_mode not in SUPPORTED_TEAM_MODES:
            raise EngineError("RULE_ENGINE_NOT_READY", "本引擎一期只支持「各自为战」阵营模式")
        if self.color_restricted_discard:
            raise EngineError("RULE_ENGINE_NOT_READY", "本引擎一期未实现「垫牌红黑限制」变体")

    @classmethod
    def from_snapshot(cls, ctx: EngineContext) -> "GongzhuEngine":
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
        """`game.next`：上一局结算完、本场未结束时开下一局。"""
        if self._settlement is None:
            raise EngineError("NOT_STARTED", "还没有打完第一局")
        if self.is_finished():
            raise EngineError("BAD_ACTION", "本场已经结束")
        return self._startRound()

    def _startRound(self) -> list[dict]:
        roundNo = self.session.round_no + 1
        seed = self.base_seed + roundNo
        cards = shuffle(buildDeck(self.decks), seed)
        hands = deal(cards, SEAT_COUNT, 0)
        states = initialStates(cards)
        firstSeat, mustClub2 = self._firstLeadSeat(hands, roundNo)

        self.round = GongzhuRound(
            round_no=roundNo,
            seed=seed,
            hands=hands,
            states=states,
            first_lead_seat=firstSeat,
            must_lead_club2=mustClub2,
            turn=firstSeat,
            captured=[[] for _ in range(SEAT_COUNT)],
            played=[[] for _ in range(SEAT_COUNT)],
        )
        self.phase = PHASE_REVEAL
        self._settlement = None
        self._match_over = False
        self._match_end_reason = None

        handCount = len(hands[0])
        return [
            makeEvent(
                "event.dealt",
                {
                    "round_no": roundNo,
                    "hand_count": handCount,
                    "dealer_seat": firstSeat,
                    "decks": self.decks,
                    "first_lead_seat": firstSeat,
                    "must_lead_club2": mustClub2,
                },
                action="deal",
            ),
            makeEvent(
                "event.reveal_opened",
                {
                    "seats": list(range(SEAT_COUNT)),
                    "revealed_total": 0,
                    "allow_dim": self.allow_dim_reveal,
                    "deadline": None,
                },
                action="reveal_open",
            ),
            makeEvent(
                "event.phase_changed",
                {"phase": "reveal", "turn_seat": firstSeat, "deadline": None},
                action="phase",
            ),
            makeEvent(
                "event.turn_changed",
                {"seat": firstSeat, "phase": "reveal", "sub_phase": "reveal", "deadline": None},
                seat=firstSeat,
                action="turn",
            ),
        ]

    def _firstLeadSeat(self, hands, roundNo: int) -> tuple[int, bool]:
        """首引归属（07 §2.4）。

        首局：持 ♣2 者先出且首引必须是 ♣2；两副牌两张 ♣2 分属两人时，以发牌起点
        （座位 0）为基准逆时针先遇到者先出。
        后续每局：上局得猪张数多者先出，1:1 时按座位序靠前者。
        """
        if roundNo <= 1:
            holders = [
                seat
                for seat, hand in enumerate(hands)
                if any(card.suit == SUIT_CLUB and int(card.rank) == RANK_TWO for card in hand)
            ]
            return (min(holders) if holders else 0), True
        best = max(self._last_pig_counts) if self._last_pig_counts else 0
        if best <= 0:
            return 0, False
        for seat, count in enumerate(self._last_pig_counts):
            if count == best:
                return seat, False
        return 0, False

    # ------------------------------------------------------------ 视图

    def is_finished(self) -> bool:
        return bool(self._match_over)

    def settlement(self) -> dict | None:
        return dict(self._settlement) if self._settlement else None

    def phaseView(self) -> str:
        return PHASE_VIEW.get(self.phase, "waiting")

    def subPhase(self) -> str | None:
        if self.round is None:
            return None
        if self.phase == PHASE_REVEAL:
            return "reveal"
        if self.phase == PHASE_PLAY:
            return SUB_LEAD if not self.round.plays else SUB_FOLLOW
        return None

    def currentTurn(self) -> int | None:
        if self.round is None:
            return None
        if self.phase in (PHASE_REVEAL, PHASE_PLAY):
            return self.round.turn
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
                "reveal": None,
                "exposed": exposedView(played=[]),
                "match": self.session.asDict(),
                "result": None,
                "finished": False,
            }

        viewer = viewer_seat if isinstance(viewer_seat, int) and 0 <= viewer_seat < SEAT_COUNT else None
        seatsView = []
        for seat, hand in enumerate(rnd.hands):
            counts = countStates(
                {cardID: rnd.states[cardID] for cardID in rnd.reveal_by_seat[seat]}
            )
            seatsView.append(
                {
                    "seat": seat,
                    "hand_count": len(hand),
                    "reveal": counts,
                    # 明亮 = 亮出牌面，属于公开信息；暗亮只有计数（07 §2.5.1）
                    "bright_cards": [
                        cardID
                        for cardID in sorted(rnd.reveal_by_seat[seat])
                        if stateOf(rnd.states, cardID) == REVEAL_BRIGHT
                    ],
                    "round_score": self._roundScoreOf(seat),
                    "total_score": self.session.totals[seat],
                    "pig_count": len([card for card in rnd.captured[seat] if isPig(card)]),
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
            "reveal": self._revealView(),
            "exposed": self._exposedView(),
            "match": self.session.asDict(),
            "result": self._resultView(),
            "finished": self.is_finished(),
        }

    def _roundScoreOf(self, seat: int) -> int:
        if self._settlement is not None:
            deltas = self._settlement.get("score_delta") or []
            if seat < len(deltas):
                return int(deltas[seat])
        return 0

    def _trickView(self) -> dict:
        rnd = self.round
        if rnd is None:
            return {}
        return {
            "trick_no": rnd.trick_no,
            "lead_seat": rnd.lead_seat,
            "lead_cards": [card.id for card in rnd.lead_cards],
            "is_pair": bool(rnd.lead_cards) and isPair(rnd.lead_cards),
            "plays": [
                {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                for play in rnd.plays
            ],
        }

    def _exposedView(self) -> dict:
        """按席位摊开的已公开牌面（05 §4.5.5）：已打出 / 已收，分牌带收到者。"""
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

    def _revealView(self) -> dict:
        rnd = self.round
        if rnd is None:
            return {}
        counts = countStates(rnd.states)
        # 已声明「不亮牌」的座位不算待表态（07 §2.5，I2）
        pending = [
            seat
            for seat, hand in enumerate(rnd.hands)
            if seat not in rnd.reveal_skipped and pendingRevealableIDs(hand, rnd.states)
        ]
        return {
            "open": bool(rnd.reveal_open) and self.phase == PHASE_REVEAL,
            "revealed_total": counts["bright"] + counts["dim"],
            "bright_total": counts["bright"],
            "dim_total": counts["dim"],
            "pending_seats": pending,
            "skipped_seats": sorted(rnd.reveal_skipped),
            "allow_dim": self.allow_dim_reveal,
            "allow_no_reveal": self.allow_no_reveal,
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
            # 结算亮牌 / 分牌明细：快照刷新后仍要能显示（改正 #5，05 §4.5.5）
            "detail": self._settlement.get("detail"),
        }

    # ------------------------------------------------------------ 合法动作

    def legal_actions(self, seat: int) -> dict:
        rnd = self.round
        if rnd is None or seat is None or not (0 <= int(seat) < SEAT_COUNT):
            return {"actions": []}
        seat = int(seat)
        if self.phase not in (PHASE_REVEAL, PHASE_PLAY):
            return {"actions": []}
        hand = rnd.hands[seat]
        actions: list[dict] = []

        if self.phase == PHASE_REVEAL and rnd.reveal_open:
            pending = pendingRevealableIDs(sortHand(hand), rnd.states)
            # 已显式「不亮牌」的座位本局不再亮，也不再出现「不亮牌」按钮（07 §2.5，I2）
            if pending and seat not in rnd.reveal_skipped:
                for cardID in pending:
                    actions.append(
                        {
                            "action": "reveal",
                            "mode": REVEAL_BRIGHT,
                            "cards": [cardID],
                            "label": f"明亮 {cardText(cardID)}",
                        }
                    )
                    if self.allow_dim_reveal:
                        actions.append(
                            {
                                "action": "reveal",
                                "mode": REVEAL_DIM,
                                "cards": [cardID],
                                "label": f"暗亮 {cardText(cardID)}",
                            }
                        )
                # 文案必须带对象，与升级「不亮主」区分（05 §4.5.2）
                if self.allow_no_reveal:
                    actions.append({"action": "reveal_skip", "cards": [], "label": "不亮牌"})

        if seat == rnd.turn:
            if not rnd.plays:
                mustClub2 = rnd.must_lead_club2 and rnd.trick_no == 1
                options = enumerateLeads(
                    hand, self.decks, rnd.states, rnd.suit_opened, mustLeadClub2=mustClub2
                )
            else:
                options = enumerateFollows(hand, self._leadDict(), self.decks, rnd.states, rnd.suit_opened)
            for option in options:
                actions.append(
                    {
                        "action": "play",
                        "cards": [card.id for card in option["cards"]],
                        "kind": option.get("kind"),
                        "label": option.get("label", ""),
                    }
                )
        return {"actions": actions}

    def _leadDict(self) -> dict:
        rnd = self.round
        return {
            "suit": rnd.lead_cards[0].suit,
            "cards": list(rnd.lead_cards),
            "isPair": isPair(rnd.lead_cards),
        }

    # ------------------------------------------------------------ 推进

    def apply(self, seat: int, action: dict) -> list[dict]:
        if self.round is None:
            raise EngineError("NOT_STARTED", "本局还没有发牌")
        if seat is None or not (0 <= int(seat) < SEAT_COUNT):
            raise EngineError("NO_SEAT", "观战者不能操作牌局")
        actionID = str((action or {}).get("action") or "")
        if actionID == "reveal":
            return self._applyReveal(int(seat), action or {})
        if actionID == "reveal_skip":
            return self._applySkipReveal(int(seat))
        if actionID == "play":
            return self._applyPlay(int(seat), action or {})
        if actionID == "pass":
            raise EngineError("PASS_NOT_ALLOWED", "拱猪没有「过」，每人必须出牌")
        raise EngineError("BAD_ACTION", f"不支持的动作：{actionID or '(空)'}")

    def _applyReveal(self, seat: int, action: dict) -> list[dict]:
        if self.phase != PHASE_REVEAL or not self.round.reveal_open:
            raise EngineError("REVEAL_CLOSED", "亮牌阶段已结束")
        rnd = self.round
        hand = rnd.hands[seat]
        cardIDs = [str(item) for item in (action.get("cards") or [])]
        mode = str(action.get("mode") or REVEAL_BRIGHT)
        if seat in rnd.reveal_skipped:
            raise EngineError("BAD_REVEAL", "你已经选择不亮牌，本局不能再亮")
        validateReveal(rnd.states, [card.id for card in hand], cardIDs, mode, self.allow_dim_reveal)
        rnd.states = applyReveal(rnd.states, cardIDs, mode)
        rnd.reveal_by_seat[seat] |= set(cardIDs)
        counts = countStates(rnd.states)

        events = [
            makeEvent(
                "event.revealed",
                {
                    "seat": seat,
                    "mode": mode,
                    # 暗亮绝不下发牌面（07 §2.5.1）
                    "cards": cardIDs if mode == REVEAL_BRIGHT else None,
                    "count": len(cardIDs),
                    "revealed_total": counts["bright"] + counts["dim"],
                },
                seat=seat,
                action="reveal",
                # 事件日志（落库、可被历史接口读到）同样不得留暗亮牌面
                cards=cardIDs if mode == REVEAL_BRIGHT else [],
            )
        ]
        forced = forcedCard(rnd.states)
        if forced:
            owner = self._ownerOf(forced)
            rnd.states[forced] = REVEAL_BRIGHT
            if owner is not None:
                rnd.reveal_by_seat[owner].add(forced)
            events.append(
                makeEvent(
                    "event.reveal_forced",
                    {"seat": owner, "card": forced},
                    seat=owner,
                    action="reveal_forced",
                    cards=[forced],
                )
            )
        # 所有座位都表态后亮牌窗自动关闭（I2 拍板，07 §2.5「亮牌窗关闭」）
        events.extend(self._maybeCloseReveal())
        return events

    def _applySkipReveal(self, seat: int) -> list[dict]:
        """显式「不亮牌」（07 §2.5，I2）：按座位整局生效，不改牌的三态。

        逼亮**不豁免**已声明的座位（拍板口径）：跳过只是不再主动亮，
        若其手里最后一张可亮牌成为全场最后一张，仍由 `forcedCard` 强制明亮。
        """
        if self.phase != PHASE_REVEAL or not self.round.reveal_open:
            raise EngineError("REVEAL_CLOSED", "亮牌阶段已结束")
        if not self.allow_no_reveal:
            raise EngineError("BAD_REVEAL", "本场不允许「不亮牌」，只能亮或直接等首引")
        rnd = self.round
        if seat in rnd.reveal_skipped:
            raise EngineError("BAD_REVEAL", "你已经选择不亮牌了")
        pending = pendingRevealableIDs(rnd.hands[seat], rnd.states)
        if not pending:
            raise EngineError("BAD_REVEAL", "你手里没有可亮的牌")
        rnd.reveal_skipped.add(seat)

        events = [
            makeEvent(
                "event.reveal_skipped",
                {"seat": seat, "skipped_seats": sorted(rnd.reveal_skipped)},
                seat=seat,
                action="reveal_skip",
                # 只记动作，不带牌面、不带剩余张数（隐私边界同暗亮，07 §2.5.1）
                cards=[],
            )
        ]
        events.extend(self._maybeCloseReveal())
        return events

    def _revealSettled(self) -> bool:
        """四个座位是否都已表态：亮完手里的可亮牌、显式不亮、或本来就无可亮牌。"""
        rnd = self.round
        for seat, hand in enumerate(rnd.hands):
            if seat in rnd.reveal_skipped:
                continue
            if pendingRevealableIDs(hand, rnd.states):
                return False
        return True

    def _maybeCloseReveal(self) -> list[dict]:
        """全员表态后自动关窗（I2 拍板）；首引 `play` 仍是兜底关闭路径。"""
        if self.phase != PHASE_REVEAL or not self.round.reveal_open:
            return []
        if not self._revealSettled():
            return []
        return self._closeReveal()

    def _closeReveal(self) -> list[dict]:
        rnd = self.round
        if self.phase != PHASE_REVEAL:
            return []
        rnd.reveal_open = False
        self.phase = PHASE_PLAY
        return [
            makeEvent(
                "event.reveal_closed",
                {"revealed_summary": self._revealSummary()},
                action="reveal_closed",
            ),
            makeEvent(
                "event.phase_changed",
                {"phase": "play", "turn_seat": rnd.turn, "deadline": None},
                action="phase",
            ),
        ]

    def _ownerOf(self, cardID: str) -> int | None:
        for seat, hand in enumerate(self.round.hands):
            for card in hand:
                if card.id == cardID:
                    return seat
        return None

    def _applyPlay(self, seat: int, action: dict) -> list[dict]:
        rnd = self.round
        events: list[dict] = []
        if self.phase not in (PHASE_REVEAL, PHASE_PLAY):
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

        lead = self._leadDict() if rnd.plays else None
        mustClub2 = rnd.must_lead_club2 and rnd.trick_no == 1 and not rnd.plays
        validatePlay(
            hand,
            cards,
            lead,
            self.decks,
            rnd.states,
            rnd.suit_opened,
            mustLeadClub2=mustClub2,
        )

        # 校验通过后才关亮牌窗：非法动作不得把 REVEAL 推进成 PLAY（07 §2.5「开局后不可亮」）
        if self.phase == PHASE_REVEAL:
            events.extend(self._closeReveal())

        for card in cards:
            hand.remove(card)
        if not rnd.plays:
            rnd.lead_seat = seat
            rnd.lead_cards = list(cards)
        rnd.plays.append({"seat": seat, "cards": list(cards)})
        rnd.played[seat].extend(cards)

        events.append(
            makeEvent(
                "event.played",
                {
                    "seat": seat,
                    "cards": cardIDs,
                    "pattern": self._patternOf(cards, lead),
                    "declared_wild": [],
                    "hand_count": len(hand),
                },
                seat=seat,
                action="play",
                cards=cardIDs,
            )
        )

        if len(rnd.plays) >= SEAT_COUNT:
            events.extend(self._resolveTrick())
        else:
            rnd.turn = (seat + 1) % SEAT_COUNT
            events.append(self._turnEvent())
        return events

    def _patternOf(self, cards, lead) -> dict:
        from game.families.gongzhu.compare import followsSuit, playKind

        kind = playKind(cards)
        if lead is not None and not followsSuit(cards, lead["suit"]):
            kind = "discard"
        return {
            "kind": kind,
            "count": len(cards),
            "key_rank": max(card.order for card in cards),
            "is_bomb": False,
        }

    def _turnEvent(self) -> dict:
        rnd = self.round
        return makeEvent(
            "event.turn_changed",
            {
                "seat": rnd.turn,
                "phase": "play",
                "sub_phase": SUB_LEAD if not rnd.plays else SUB_FOLLOW,
                "deadline": None,
            },
            seat=rnd.turn,
            action="turn",
        )

    def _revealSummary(self) -> list[dict]:
        rnd = self.round
        summary = []
        for seat in range(SEAT_COUNT):
            counts = countStates(
                {cardID: rnd.states[cardID] for cardID in rnd.reveal_by_seat[seat]}
            )
            summary.append(
                {
                    "seat": seat,
                    "mode": None,
                    "count": counts["bright"] + counts["dim"],
                    "bright": counts["bright"],
                    "dim": counts["dim"],
                }
            )
        return summary

    def _resolveTrick(self) -> list[dict]:
        rnd = self.round
        leadSuit = rnd.lead_cards[0].suit
        plays = [play["cards"] for play in rnd.plays]
        winnerIndex = trickWinner(leadSuit, plays)
        winnerSeat = rnd.plays[winnerIndex]["seat"]
        trickCards = [card for cards in plays for card in cards]
        points = self._pointsOf(trickCards)
        rnd.last_trick = lastTrickView(
            trickNo=rnd.trick_no,
            leadSeat=rnd.lead_seat,
            winnerSeat=winnerSeat,
            winnerTeamNo=0,
            points=points,
            plays=[
                {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                for play in rnd.plays
            ],
        )
        rnd.captured[winnerSeat].extend(trickCards)
        rnd.suit_opened |= {card.suit for card in trickCards}

        events = [
            makeEvent(
                "event.trick_settled",
                {
                    "trick_no": rnd.trick_no,
                    "lead_seat": rnd.lead_seat,
                    "winner_seat": winnerSeat,
                    "winner_team_no": 0,
                    "points": points,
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
        rnd.lead_seat = winnerSeat
        rnd.turn = winnerSeat
        rnd.trick_no += 1

        if all(not hand for hand in rnd.hands):
            events.extend(self._settleRound())
        else:
            events.append(self._turnEvent())
        return events

    def _pointsOf(self, cards) -> int:
        total = 0
        for card in cards:
            if isPig(card):
                total -= 100
            elif isSheep(card):
                total += 100
            elif isHeart(card):
                total += heartPoints(card.rank)
            elif isTransformer(card):
                total += 0
        return total

    def _settleRound(self) -> list[dict]:
        rnd = self.round
        result = settleRound(rnd.captured, rnd.states, self.decks)
        deltas = result["score_delta"]
        progress = self.session.addRound(deltas)

        self._last_pig_counts = [
            len([card for card in rnd.captured[seat] if isPig(card)]) for seat in range(SEAT_COUNT)
        ]
        over, reason = self.session.shouldEnd()
        self._match_over = over
        self._match_end_reason = reason
        self.phase = PHASE_MATCH_END if over else PHASE_SETTLE

        # 单局赢家 = 本局分最高者（07 §2.11：正分为赢，并列取座位序靠前者）。
        # 无人得正分时该局不计 winCount（见 `MatchSession.winCounts`），这里仍回填最高分座位。
        winnerSeat = roundWinnerSeat(deltas)

        detail = dict(result["detail"])
        detail.update(
            {
                "round_no": rnd.round_no,
                "dealer_seat": rnd.first_lead_seat,
                "totals": progress["totals"],
                "ranking": self.session.ranking(),
                "target_score": self.target_score,
                "round_limit": self.round_limit,
                "allow_dim_reveal": self.allow_dim_reveal,
                "allow_no_reveal": self.allow_no_reveal,
                "reveal": self._revealDetail(rnd),
            }
        )

        settlement = {
            "round_no": rnd.round_no,
            "score_unit": "point",
            "score_delta": deltas,
            "winner_team_no": 0,
            "winner_seat": winnerSeat,
            "detail": detail,
            "summary": self._summaryOf(rnd, deltas, result["detail"]["seats"]),
            "match_over": bool(over),
            "match_end_reason": reason,
        }
        self._settlement = settlement
        return [
            makeEvent(
                "event.round_settled",
                {
                    "round_no": settlement["round_no"],
                    "score_unit": settlement["score_unit"],
                    "score_delta": settlement["score_delta"],
                    "winner_team_no": 0,
                    "winner_seat": winnerSeat,
                    "detail": detail,
                    "summary": settlement["summary"],
                    "match_over": settlement["match_over"],
                    "match_end_reason": reason,
                },
                action="round_settle",
            )
        ]

    def _revealDetail(self, rnd: GongzhuRound) -> dict:
        """结算明细里的亮牌：明亮给牌面，暗亮只给张数（07 §2.5.1）。"""
        detail: dict = {}
        for seat in range(SEAT_COUNT):
            revealed = rnd.reveal_by_seat[seat]
            detail[str(seat)] = {
                "bright": sorted(
                    cardID for cardID in revealed if stateOf(rnd.states, cardID) == REVEAL_BRIGHT
                ),
                "dim": len(
                    [cardID for cardID in revealed if stateOf(rnd.states, cardID) == REVEAL_DIM]
                ),
            }
        return detail

    def _summaryOf(self, rnd: GongzhuRound, deltas, seatDetails) -> str:
        parts = []
        for seat, value in enumerate(deltas):
            mark = ""
            if seatDetails[seat].get("slam"):
                mark = "（满贯）"
            elif seatDetails[seat].get("all_red"):
                mark = "（满红）"
            elif seatDetails[seat].get("blank_squeeze"):
                mark = "（空压）"
            parts.append(f"座位{seat} {value:+d}{mark}")
        return f"第 {rnd.round_no} 局：" + "，".join(parts)

    # ------------------------------------------------------------ 重放

    def to_state(self) -> dict:
        """完整内部状态（含手牌明文）：只给回放/排障，绝不下发。"""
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
                "hands": {str(seat): [card.id for card in hand] for seat, hand in enumerate(rnd.hands)},
                "reveal": dict(rnd.states),
                "turn": rnd.turn,
                "trick_no": rnd.trick_no,
                "lead_seat": rnd.lead_seat,
                "lead_cards": [card.id for card in rnd.lead_cards],
                "plays": [
                    {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                    for play in rnd.plays
                ],
                "captured": {
                    str(seat): [card.id for card in cards] for seat, cards in enumerate(rnd.captured)
                },
                "played": {
                    str(seat): [card.id for card in cards] for seat, cards in enumerate(rnd.played)
                },
                "suit_opened": sorted(rnd.suit_opened),
                "reveal_by_seat": {
                    str(seat): sorted(cardIDs) for seat, cardIDs in enumerate(rnd.reveal_by_seat)
                },
                "reveal_skipped": sorted(rnd.reveal_skipped),
                "first_lead_seat": rnd.first_lead_seat,
                "must_lead_club2": rnd.must_lead_club2,
                "reveal_open": rnd.reveal_open,
                "last_trick": rnd.last_trick,
            }
        return state
