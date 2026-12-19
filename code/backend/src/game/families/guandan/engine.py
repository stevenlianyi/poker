r"""掼蛋引擎：状态机与事件（07 第 3 章、§5.1；契约见 03 §5.3）。

```
INIT → DEAL →（TRIBUTE：贡牌/还贡/抗贡）→ PLAY → SETTLE → NEXT_ROUND / MATCH_END
PLAY 内部：LEAD（领出）→ FOLLOW（逐家跟牌/过）→ 回到 LEAD 或 SETTLE
```

纯函数边界（03 §5.2）：不触库、不读环境变量、不写文件、不碰时钟；随机只来自 `seed`
（每局 `seed = 场次 seed + 局号`）。`seq`/`ts` 与落库由 `realtime` 层补。

事件名按 04 §9.5 与 plan/README 的**冻结清单**（任务书里的 `event.tribute /
event.return_tribute / event.anti_tribute / event.settled / event.match_ended` 是简写）：

| 简写 | 落地事件 |
| --- | --- |
| `event.tribute` | `event.tributed`（进贡触发时先发 `event.tribute_opened`） |
| `event.return_tribute` | `event.returned` |
| `event.anti_tribute` | `event.tribute_resisted` |
| `event.played` / `event.pass` | `event.played` / `event.passed` |
| `event.settled` | `event.round_settled` + `event.ace_result` |
| `event.match_ended` | `event.game_finished`（由 `RoomActor` 在 `is_finished()` 后广播） |

隐私边界：`public_state()` 是唯一对外出口，手牌明文只给本人；贡牌牌面公开
（`event.tributed`），还贡牌面也公开（07 §3.6）。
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
from game.cards import buildDeck, cardText, cardsText, deal, indexByID, shuffle, sortHand
from game.exposed import exposedView, lastTrickView
from game.families.guandan import tribute as tributeMod
from game.families.guandan.follow import (
    enumerateFollows,
    enumerateLeads,
    validateFollow,
    validateLead,
)
from game.families.guandan.patterns import levelRank, rankLabelOf
from game.families.guandan.session import GuandanSession, teamOf
from game.families.guandan.wild import declaredText

__all__ = ["GuandanEngine", "GuandanRound", "PHASE_TRIBUTE"]

PHASE_TRIBUTE = "TRIBUTE"
SUB_TRIBUTE = "tribute"
SUB_RETURN = "return"

PHASE_VIEW_LOCAL = dict(PHASE_VIEW)
PHASE_VIEW_LOCAL[PHASE_TRIBUTE] = "tribute"

SEAT_COUNT = 4
DECK_COUNT = 2
HAND_SIZE = 27

STEP_TRIBUTE = "tribute"
STEP_RETURN = "return"


@dataclass
class GuandanRound:
    """单局状态（含手牌明文，只在引擎内流转，绝不直接下发）。"""

    round_no: int
    seed: int
    level: int
    first_lead: int
    hands: list[list]
    phase: str = PHASE_PLAY
    tribute: object | None = None
    steps: list = field(default_factory=list)
    step_index: int = 0
    tributed: list = field(default_factory=list)
    returned: list = field(default_factory=list)
    turn: int = 0
    trick_no: int = 1
    lead_seat: int | None = None
    lead_cards: list = field(default_factory=list)
    lead_pattern: object | None = None
    plays: list = field(default_factory=list)
    passed: set = field(default_factory=set)
    awaiting: set = field(default_factory=set)
    last_play: dict | None = None
    ranks: list = field(default_factory=list)
    reports: dict = field(default_factory=dict)
    plays_made: int = 0
    passes_made: int = 0
    # 接风：上一墩赢家已出完，下一墩由对家领出；下一墩首手打出后清空
    relay_seat: int | None = None
    # 本局各席已打出的牌：摊牌区与重连补齐都用它（05 §4.5.5）
    played: list[list] = field(default_factory=list)
    # 最近一墩已结算的公开视图（04 §9.6，U3）；无已完成墩时为 None
    last_trick: dict | None = None


class GuandanEngine(RuleEngine):
    """掼蛋引擎（4 人 2 队，2 副 108 张，每人 27 张）。"""

    family_code = "guandan"

    def __init__(self, params: dict | None = None, seed: int = 0, seats=(),
                 game_id: int = 0):
        self.params = dict(params or {})
        self.decks = int(self.params.get("decks") or DECK_COUNT)
        self.players = int(self.params.get("players") or SEAT_COUNT)
        if self.decks != DECK_COUNT or self.players != SEAT_COUNT:
            raise EngineError("BAD_ACTION", "掼蛋固定 2 副牌、4 人")

        self.level_start = int(self.params.get("level_start") or 2)
        self.ace_must_play = bool(self.params.get("ace_must_play", True))
        self.pass_ace_requires = str(self.params.get("pass_ace_requires") or "not_last")
        self.reset_after_three_ace_fail = bool(
            self.params.get("reset_after_three_ace_fail", True)
        )
        self.streak_bonus = bool(self.params.get("streak_bonus", False))
        self.anti_tribute_mode = str(
            self.params.get("anti_tribute_mode") or tributeMod.ANTI_TOTAL
        )
        self.report_threshold = int(self.params.get("report_threshold") or 10)
        self.return_max = tributeMod.returnMaxOf(self.params)
        self.return_restriction = str(
            self.params.get("return_restriction") or "any_under_10"
        )
        self.turn_timeout = dict(
            self.params.get("turn_timeout") or {"enabled": False, "seconds": 0}
        )

        self.base_seed = int(seed or 0)
        self.seats = list(seats or ())
        self.game_id = int(game_id or 0)

        # 首局先手：07 §0.3 允许的随机点之一，只由 seed 派生
        self.session = GuandanSession(
            levelStart=self.level_start,
            seats=SEAT_COUNT,
            passAceRequires=self.pass_ace_requires,
            resetAfterThreeAceFail=self.reset_after_three_ace_fail,
            streakBonus=self.streak_bonus,
        )
        self.round: GuandanRound | None = None
        self.phase = PHASE_INIT
        self._settlement: dict | None = None
        self._match_over = False
        self._match_end_reason: str | None = None

    # ------------------------------------------------------------ 构造

    @classmethod
    def from_snapshot(cls, ctx: EngineContext) -> "GuandanEngine":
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
        cards = shuffle(buildDeck(DECK_COUNT, 2), seed)
        hands = deal(cards, SEAT_COUNT, 0)
        level = self.session.levelInPlay()
        defaultLead = (self.base_seed + roundNo) % SEAT_COUNT

        rnd = GuandanRound(
            round_no=roundNo,
            seed=seed,
            level=level,
            first_lead=defaultLead,
            hands=hands,
            turn=defaultLead,
            played=[[] for _ in range(SEAT_COUNT)],
        )
        plan = tributeMod.TributePlan(
            tributeMod.MODE_NONE, (), False, defaultLead, (), (), ""
        )
        if roundNo >= 2 and self.session.last_ranking:
            plan = tributeMod.planTribute(
                hands, self.session.last_ranking, level, self.anti_tribute_mode
            )
        rnd.tribute = plan
        if plan.first_lead is not None:
            rnd.first_lead = int(plan.first_lead)
        rnd.turn = rnd.first_lead

        events: list[dict] = [
            makeEvent(
                "event.dealt",
                {
                    "round_no": roundNo,
                    "hand_count": len(hands[0]),
                    "dealer_seat": rnd.first_lead,
                    "first_lead_seat": rnd.first_lead,
                    "decks": DECK_COUNT,
                    "level_no": level,
                    "tribute_mode": plan.mode,
                },
                action="deal",
            )
        ]

        if plan.mode != tributeMod.MODE_NONE:
            events.append(
                makeEvent(
                    "event.tribute_opened",
                    {
                        "mode": plan.mode,
                        "pairs": [
                            {
                                "from_seat": int(item["from_seat"]),
                                "to_seat": int(item["to_seat"]),
                            }
                            for item in plan.pairs
                        ],
                        "deadline": None,
                    },
                    action="tribute_open",
                )
            )
            if plan.resisted:
                events.append(
                    makeEvent(
                        "event.tribute_resisted",
                        {
                            "seats": [int(seat) for seat in plan.payers],
                            "reason": "two_big_jokers",
                        },
                        action="tribute_resist",
                    )
                )

        if plan.pairs and not plan.resisted:
            rnd.steps = [
                (STEP_TRIBUTE, int(item["from_seat"]), int(item["to_seat"]), item)
                for item in plan.pairs
            ] + [
                (STEP_RETURN, int(item["to_seat"]), int(item["from_seat"]), None)
                for item in plan.pairs
            ]
            rnd.step_index = 0
            rnd.phase = PHASE_TRIBUTE
            rnd.turn = rnd.steps[0][1]
            self.phase = PHASE_TRIBUTE
            events.append(
                makeEvent(
                    "event.phase_changed",
                    {"phase": "tribute", "turn_seat": rnd.turn, "deadline": None},
                    action="phase",
                )
            )
        else:
            rnd.phase = PHASE_PLAY
            self.phase = PHASE_PLAY
            events.append(
                makeEvent(
                    "event.phase_changed",
                    {"phase": "play", "turn_seat": rnd.turn, "deadline": None},
                    action="phase",
                )
            )

        self.round = rnd
        self._settlement = None
        self._match_over = False
        self._match_end_reason = None
        events.append(self._turnEvent())
        return events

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
        if self.phase == PHASE_TRIBUTE:
            step = self._currentStep()
            return SUB_RETURN if step and step[0] == STEP_RETURN else SUB_TRIBUTE
        if self.phase == PHASE_PLAY:
            return SUB_FOLLOW if rnd.lead_cards else SUB_LEAD
        return None

    def currentTurn(self) -> int | None:
        rnd = self.round
        if rnd is None:
            return None
        if self.phase in (PHASE_TRIBUTE, PHASE_PLAY):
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
                "exposed": exposedView(played=[]),
                "level_no": self.session.levelInPlay(),
                "wild": self._wildView(),
                "trump_mode": None,
                "trump_suit": None,
                "teams": self.session.teams(),
                "tribute": None,
                "score": self._scoreView(),
                "match": self.session.asDict(),
                "result": None,
                "finished": False,
            }

        viewer = (
            viewer_seat
            if isinstance(viewer_seat, int) and 0 <= viewer_seat < SEAT_COUNT
            else None
        )
        deltas = self._levelDeltas()
        seatsView = []
        for seat, hand in enumerate(rnd.hands):
            rank = rnd.ranks.index(seat) + 1 if seat in rnd.ranks else 0
            seatsView.append(
                {
                    "seat": seat,
                    "hand_count": len(hand),
                    "team_no": teamOf(seat),
                    "round_score": int(deltas[seat]),
                    "total_score": self.session.levelOfSeat(seat),
                    "level_no": self.session.levelOfSeat(seat),
                    "rank": rank,
                    "report": bool(0 < len(hand) <= self.report_threshold),
                    "reveal": {"bright": 0, "dim": 0},
                    "bright_cards": [],
                }
            )

        return {
            "round_no": rnd.round_no,
            "phase": self.phaseView(),
            "sub_phase": self.subPhase(),
            "turn": self.currentTurn(),
            "hand": (
                [card.id for card in sortHand(rnd.hands[viewer])]
                if viewer is not None
                else []
            ),
            "hand_count": [len(hand) for hand in rnd.hands],
            "seats": seatsView,
            "legal": self.legal_actions(viewer) if viewer is not None else {"actions": []},
            "trick": self._trickView(),
            "last_trick": rnd.last_trick,
            "exposed": self._exposedView(),
            "level_no": rnd.level,
            "wild": self._wildView(),
            "trump_mode": None,
            "trump_suit": None,
            "teams": self.session.teams(),
            "tribute": self._tributeView(),
            "score": self._scoreView(),
            "match": self.session.asDict(),
            "result": self._resultView(),
            "finished": self.is_finished(),
        }

    def _wildView(self) -> dict:
        level = self.round.level if self.round else self.session.levelInPlay()
        return {
            "suit": "H",
            "rank": levelRank(level),
            "label": f"♥{rankLabelOf(level)}",
            "desc": "逢人配（红桃级牌）",
        }

    def _tributeView(self) -> dict | None:
        rnd = self.round
        if rnd is None or rnd.tribute is None:
            return None
        plan = rnd.tribute
        if plan.mode == tributeMod.MODE_NONE:
            return None
        view = plan.asView()
        view["tributed"] = [
            {
                "from_seat": int(item["from_seat"]),
                "to_seat": int(item["to_seat"]),
                "card": item["card"],
                "is_big": bool(item.get("is_big")),
            }
            for item in rnd.tributed
        ]
        view["returned"] = [dict(item) for item in rnd.returned]
        step = self._currentStep()
        view["stage"] = "return" if step and step[0] == STEP_RETURN else "tribute"
        view["open"] = bool(self.phase == PHASE_TRIBUTE)
        return view

    def _scoreView(self) -> dict:
        rnd = self.round
        return {
            "level_no": rnd.level if rnd else self.session.levelInPlay(),
            "teams": self.session.teams(),
            "ace_fail": list(self.session.ace_fail),
            "pass_ace_requires": self.session.pass_ace_requires,
            "report_threshold": self.report_threshold,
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
            "lead_pattern": (
                rnd.lead_pattern.asDict() if rnd.lead_pattern is not None else None
            ),
            "relay_seat": rnd.relay_seat,
            "plays": [
                {
                    "seat": play["seat"],
                    "cards": [card.id for card in play["cards"]],
                    "kind": play["pattern"].kind,
                }
                for play in rnd.plays
            ],
            "passed": sorted(int(seat) for seat in rnd.passed),
        }

    def _exposedView(self) -> dict:
        """按席位摊开的已公开牌面（05 §4.5.5）：掼蛋无收牌，只有已打出的牌。"""
        rnd = self.round
        if rnd is None:
            return exposedView(played=[])
        return exposedView(played=[[card.id for card in cards] for cards in rnd.played])

    def _levelDeltas(self) -> list[int]:
        if not self._settlement:
            return [0] * SEAT_COUNT
        deltas = self._settlement.get("score_delta") or []
        return [int(deltas[seat]) if seat < len(deltas) else 0 for seat in range(SEAT_COUNT)]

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

        if self.phase == PHASE_TRIBUTE:
            step = self._currentStep()
            if step is None or seat != step[1]:
                return {"actions": []}
            if step[0] == STEP_TRIBUTE:
                entry = step[3] or {}
                card = entry.get("card")
                if card is None:
                    return {"actions": []}
                return {
                    "actions": [
                        {
                            "action": "tribute",
                            "cards": [card.id],
                            "label": f"进贡 {cardText(card.key)}",
                        }
                    ]
                }
            candidates = tributeMod.returnCandidates(
                rnd.hands[seat], rnd.level, self.return_max, self.return_restriction
            )
            return {
                "actions": [
                    {
                        "action": "return_tribute",
                        "cards": [card.id],
                        "label": f"还贡 {cardText(card.key)}",
                    }
                    for card in candidates
                ]
            }

        if self.phase != PHASE_PLAY or seat != rnd.turn:
            return {"actions": []}

        hand = rnd.hands[seat]
        if not hand:
            return {"actions": []}
        if rnd.lead_cards:
            # 跟牌要比的不是「本墩最初领出的牌」，而是当前桌面最大的那一手
            # （`last_play`）；同点同型先出为大，后手必须严格更大（07 §3.4）。
            current = rnd.last_play or {
                "cards": rnd.lead_cards,
                "pattern": rnd.lead_pattern,
            }
            options = enumerateFollows(
                hand,
                {"cards": current["cards"], "pattern": current["pattern"]},
                rnd.level,
            )
            actions = [self._playAction(option) for option in options]
            if actions:
                # 候选枚举只是「能出什么」的提示，同一牌型可选的牌实例组合远多于
                # 枚举上限（如四张 6 里任取三张）：额外给一条任选出牌动作，前端
                # 允许提交任意选择，由 validateFollow 判定牌型/大小（07 §3.10）。
                actions.append(self._openPlayAction())
            # 跟牌可以过；领出必须出牌（07 §3.2）
            actions.append({"action": "pass", "cards": [], "label": "过"})
            return {"actions": actions}

        options = enumerateLeads(hand, rnd.level)
        actions = [self._playAction(option) for option in options]
        if actions:
            # 领出同理：三带一/三带二/四带二的配牌、同点数多副本炸弹等组合不可穷举，
            # 具体候选仍用于亮暗提示，提交后由 validateLead 判定。
            actions.append(self._openPlayAction())
        return {"actions": actions}

    def _openPlayAction(self) -> dict:
        """任选提交动作（v0.3.4 后修订）：`cards=[] + open=true`，不带 count。

        前端只在选中牌不匹配具体候选时用它兜底；是否合法、算什么牌型、能否压住
        上一手一律由服务端 `validateLead` / `validateFollow` 判定（04 §9.6）。
        """
        return {"action": "play", "cards": [], "open": True, "label": "出牌"}

    def _playAction(self, option: dict) -> dict:
        pattern = option["pattern"]
        keys = cardsText(option["cards"])
        return {
            "action": "play",
            "cards": [card.id for card in option["cards"]],
            "kind": pattern.kind,
            "label": f"{pattern.label} {keys}",
            "declared_wild": [dict(item) for item in pattern.declared],
        }

    # ------------------------------------------------------------ 推进

    def apply(self, seat: int, action: dict) -> list[dict]:
        if self.round is None:
            raise EngineError("NOT_STARTED", "本局还没有发牌")
        if seat is None or not (0 <= int(seat) < SEAT_COUNT):
            raise EngineError("NO_SEAT", "观战者不能操作牌局")
        seat = int(seat)
        actionID = str((action or {}).get("action") or "")
        if actionID == "tribute":
            return self._applyTribute(seat, action or {})
        if actionID == "return_tribute":
            return self._applyReturn(seat, action or {})
        if actionID == "play":
            return self._applyPlay(seat, action or {})
        if actionID == "pass":
            return self._applyPass(seat)
        raise EngineError("BAD_ACTION", f"不支持的动作：{actionID or '(空)'}")

    # ------------------------------------------------------------ 贡牌

    def _currentStep(self):
        rnd = self.round
        if rnd is None or rnd.step_index >= len(rnd.steps):
            return None
        return rnd.steps[rnd.step_index]

    def _applyTribute(self, seat: int, action: dict) -> list[dict]:
        rnd = self.round
        if self.phase != PHASE_TRIBUTE:
            raise EngineError("BAD_ACTION", "现在不是贡牌阶段")
        step = self._currentStep()
        if step is None or step[0] != STEP_TRIBUTE:
            raise EngineError("NOT_YOUR_TURN", "现在不是进贡环节")
        if seat != step[1]:
            raise EngineError("NOT_YOUR_TURN", "还没轮到你进贡")
        entry = step[3] or {}
        card = entry.get("card")
        if card is None:
            raise EngineError("BAD_ACTION", "没有可进贡的牌")
        cardIDs = [str(item) for item in (action.get("cards") or [])]
        if cardIDs and cardIDs != [card.id]:
            raise EngineError("ILLEGAL_PLAY", "进贡必须交出全手牌最大的一张（红桃级牌除外）")
        hand = rnd.hands[seat]
        if card not in hand:
            raise EngineError("NOT_IN_HAND", f"{cardText(card.id)} 不在你的手牌中")
        hand.remove(card)
        rnd.hands[step[2]].append(card)
        record = {
            "from_seat": seat,
            "to_seat": int(step[2]),
            "card": card.id,
            "is_big": bool(entry.get("big")),
        }
        rnd.tributed.append(record)
        rnd.step_index += 1
        events = [
            makeEvent(
                "event.tributed",
                dict(record),
                seat=seat,
                action="tribute",
                cards=[card.id],
            )
        ]
        events.extend(self._advanceTribute())
        return events

    def _applyReturn(self, seat: int, action: dict) -> list[dict]:
        rnd = self.round
        if self.phase != PHASE_TRIBUTE:
            raise EngineError("BAD_ACTION", "现在不是贡牌阶段")
        step = self._currentStep()
        if step is None or step[0] != STEP_RETURN:
            raise EngineError("NOT_YOUR_TURN", "现在不是还贡环节")
        if seat != step[1]:
            raise EngineError("NOT_YOUR_TURN", "还没轮到你还好贡")
        cardIDs = [str(item) for item in (action.get("cards") or [])]
        if len(cardIDs) != 1:
            raise EngineError("WRONG_CARD_COUNT", "还贡必须恰好一张")
        hand = rnd.hands[seat]
        handMap = indexByID(hand)
        if cardIDs[0] not in handMap:
            raise EngineError("NOT_IN_HAND", f"{cardIDs[0]} 不在你的手牌中")
        card = handMap[cardIDs[0]]
        allowed = {
            item.id
            for item in tributeMod.returnCandidates(
                hand, rnd.level, self.return_max, self.return_restriction
            )
        }
        if card.id not in allowed:
            raise EngineError(
                "ILLEGAL_PLAY", f"还贡只能还点数 ≤{self.return_max} 的牌"
            )
        hand.remove(card)
        rnd.hands[step[2]].append(card)
        record = {
            "from_seat": seat,
            "to_seat": int(step[2]),
            "card": card.id,
            "skipped": False,
        }
        rnd.returned.append(record)
        rnd.step_index += 1
        events = [
            makeEvent(
                "event.returned",
                dict(record),
                seat=seat,
                action="return_tribute",
                cards=[card.id],
            )
        ]
        events.extend(self._advanceTribute())
        return events

    def _advanceTribute(self) -> list[dict]:
        rnd = self.round
        events: list[dict] = []
        while rnd.step_index < len(rnd.steps):
            step = rnd.steps[rnd.step_index]
            if step[0] == STEP_RETURN:
                candidates = tributeMod.returnCandidates(
                    rnd.hands[step[1]], rnd.level, self.return_max, self.return_restriction
                )
                if not candidates:
                    # 手中没有 ≤10 的牌：免还（07 §3.10）
                    record = {
                        "from_seat": int(step[1]),
                        "to_seat": int(step[2]),
                        "card": None,
                        "skipped": True,
                    }
                    rnd.returned.append(record)
                    rnd.step_index += 1
                    events.append(
                        makeEvent(
                            "event.returned",
                            dict(record),
                            seat=int(step[1]),
                            action="return_tribute",
                        )
                    )
                    continue
            rnd.turn = int(step[1])
            events.append(self._turnEvent())
            return events

        hadTribute = bool(rnd.tributed)
        rnd.phase = PHASE_PLAY
        self.phase = PHASE_PLAY
        rnd.turn = rnd.first_lead
        events.append(
            makeEvent(
                "event.phase_changed",
                {
                    "phase": "play",
                    "turn_seat": rnd.turn,
                    "deadline": None,
                    "tribute_done": hadTribute,
                },
                action="phase",
            )
        )
        events.append(self._turnEvent())
        return events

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
        if len(set(cardIDs)) != len(cardIDs):
            raise EngineError("WRONG_CARD_COUNT", "同一张牌不能出两次")
        missing = [cardID for cardID in cardIDs if cardID not in handMap]
        if missing:
            raise EngineError("NOT_IN_HAND", f"{missing[0]} 不在你的手牌中")
        cards = [handMap[cardID] for cardID in cardIDs]

        if rnd.lead_cards:
            current = rnd.last_play or {
                "cards": rnd.lead_cards,
                "pattern": rnd.lead_pattern,
            }
            pattern = validateFollow(
                hand,
                cards,
                {"cards": current["cards"], "pattern": current["pattern"]},
                rnd.level,
            )
        else:
            pattern = validateLead(hand, cards, rnd.level)

        for card in cards:
            hand.remove(card)

        isLead = not rnd.lead_cards
        if isLead:
            rnd.lead_seat = seat
            rnd.lead_cards = list(cards)
            rnd.lead_pattern = pattern
            # 接风领出已经落牌，提示到此结束
            rnd.relay_seat = None
        rnd.plays.append({"seat": seat, "cards": list(cards), "pattern": pattern})
        rnd.played[seat].extend(cards)
        rnd.last_play = {"seat": seat, "cards": list(cards), "pattern": pattern}
        rnd.plays_made += 1
        rnd.passed = set()
        rnd.awaiting = {item for item in self._activeSeats() if item != seat}
        if not hand:
            rnd.ranks.append(seat)

        report = 0 < len(hand) <= self.report_threshold
        if report:
            rnd.reports[seat] = len(hand)

        events = [
            makeEvent(
                "event.played",
                {
                    "seat": seat,
                    "cards": [card.id for card in cards],
                    "pattern": pattern.asDict(),
                    "declared_wild": [dict(item) for item in pattern.declared],
                    "declared_text": declaredText(pattern.declared),
                    "hand_count": len(hand),
                    "report_count": len(hand) if report else None,
                },
                seat=seat,
                action="play",
                cards=[card.id for card in cards],
            )
        ]

        if self._shouldFinish():
            events.extend(self._settleRound())
            return events
        if not rnd.awaiting:
            events.extend(self._resolveTrick())
            return events
        rnd.turn = self._nextSeat(seat, rnd.awaiting)
        events.append(self._turnEvent())
        return events

    def _applyPass(self, seat: int) -> list[dict]:
        rnd = self.round
        if self.phase != PHASE_PLAY:
            raise EngineError("BAD_ACTION", "本局不在出牌阶段")
        if seat != rnd.turn:
            raise EngineError("NOT_YOUR_TURN", "还没轮到你出牌")
        if not rnd.lead_cards:
            raise EngineError("PASS_NOT_ALLOWED", "领出必须出牌，不能过")
        if seat in rnd.passed:
            raise EngineError("BAD_ACTION", "本轮已经过，不能再过")
        rnd.passed.add(seat)
        rnd.passes_made += 1
        events = [makeEvent("event.passed", {"seat": seat}, seat=seat, action="pass")]
        if rnd.passed >= rnd.awaiting:
            events.extend(self._resolveTrick())
            return events
        rnd.turn = self._nextSeat(seat, rnd.awaiting - rnd.passed)
        events.append(self._turnEvent())
        return events

    def _resolveTrick(self) -> list[dict]:
        rnd = self.round
        last = rnd.last_play or {"seat": rnd.turn}
        winnerSeat = int(last["seat"])
        rnd.last_trick = lastTrickView(
            trickNo=rnd.trick_no,
            leadSeat=rnd.lead_seat,
            winnerSeat=winnerSeat,
            winnerTeamNo=teamOf(winnerSeat),
            points=0,
            plays=[
                {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                for play in rnd.plays
            ],
            passed=rnd.passed,
        )

        # 接风：出完最后一手且其余全部 Pass → 其对家领出（07 §3.8）
        leadSeat = winnerSeat
        relay = False
        if not rnd.hands[winnerSeat]:
            partner = (winnerSeat + 2) % SEAT_COUNT
            leadSeat = partner if rnd.hands[partner] else self._nextActive(winnerSeat)
            relay = True

        events = [
            makeEvent(
                "event.trick_settled",
                {
                    "trick_no": rnd.trick_no,
                    "lead_seat": rnd.lead_seat,
                    "winner_seat": winnerSeat,
                    "winner_team_no": teamOf(winnerSeat),
                    "points": 0,
                    "relay": bool(relay),
                    "next_lead_seat": leadSeat,
                    "cards": [
                        {
                            "seat": play["seat"],
                            "cards": [card.id for card in play["cards"]],
                        }
                        for play in rnd.plays
                    ],
                },
                seat=winnerSeat,
                action="trick_settle",
            )
        ]
        rnd.trick_no += 1
        rnd.plays = []
        rnd.lead_cards = []
        rnd.lead_pattern = None
        rnd.lead_seat = None
        rnd.relay_seat = None
        rnd.passed = set()
        rnd.awaiting = set()

        if self._shouldFinish():
            events.extend(self._settleRound())
            return events

        rnd.lead_seat = leadSeat
        rnd.relay_seat = int(leadSeat) if relay else None
        rnd.turn = leadSeat
        events.append(self._turnEvent())
        return events

    def _turnEvent(self) -> dict:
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

    def _activeSeats(self) -> list[int]:
        rnd = self.round
        if rnd is None:
            return []
        return [seat for seat in range(SEAT_COUNT) if rnd.hands[seat]]

    def _nextSeat(self, fromSeat: int, candidates) -> int:
        candidateSet = {int(item) for item in candidates}
        for step in range(1, SEAT_COUNT + 1):
            seat = (int(fromSeat) + step) % SEAT_COUNT
            if seat in candidateSet:
                return seat
        return int(fromSeat)

    def _nextActive(self, fromSeat: int) -> int:
        active = self._activeSeats()
        if not active:
            return int(fromSeat)
        return self._nextSeat(fromSeat, active)

    def _shouldFinish(self) -> bool:
        rnd = self.round
        if rnd is None:
            return True
        if len(rnd.ranks) >= 3:
            return True
        if len(rnd.ranks) == 2:
            # 双下：头游与二游是对家 → 第二家出完即结束（07 §3.8）
            return teamOf(rnd.ranks[0]) == teamOf(rnd.ranks[1])
        return False

    # ------------------------------------------------------------ 结算

    def _finalRanks(self) -> list[int]:
        rnd = self.round
        ranks = list(rnd.ranks)
        rest = [seat for seat in range(SEAT_COUNT) if seat not in ranks]
        rest.sort(key=lambda seat: (len(rnd.hands[seat]), seat))
        return ranks + rest

    def _settleRound(self) -> list[dict]:
        rnd = self.round
        ranks = self._finalRanks()
        head = int(ranks[0])
        partner = (head + 2) % SEAT_COUNT
        partnerRank = ranks.index(partner) + 1 if partner in ranks else 4

        record = self.session.applyRound(
            {
                "ranks": ranks,
                "head": head,
                "partner_rank": partnerRank,
                "level_played": rnd.level,
            }
        )
        winTeam = int(record["win_team"])
        promote = int(record["promote"])
        deltas = [promote if teamOf(seat) == winTeam else 0 for seat in range(SEAT_COUNT)]
        over = self.session.passed_ace
        self._match_over = over
        self._match_end_reason = self.session.match_end_reason
        self.phase = PHASE_MATCH_END if over else PHASE_SETTLE

        detail = {
            "round_no": rnd.round_no,
            "dealer_seat": rnd.first_lead,
            "level_no": rnd.level,
            "trump_suit": None,
            "head_seat": head,
            "ranks": ranks,
            "partner_rank": partnerRank,
            "promote": promote,
            "levels": list(self.session.levels),
            "teams": self.session.teams(),
            "totals": list(self.session.totals),
            "ranking": self.session.ranking(),
            "ace": {
                "team_no": winTeam,
                "ranks": ranks,
                "passed": bool(record["passed_ace"]),
                "ace_fail_count": int(record["ace_fail_count"]),
                "reset": bool(record["ace_reset"]),
            },
            "tribute": self._tributeView(),
            "reports": {str(seat): count for seat, count in rnd.reports.items()},
            "wild": self._wildView(),
        }
        settlement = {
            "round_no": rnd.round_no,
            "score_unit": "level",
            "score_delta": deltas,
            "winner_team_no": winTeam,
            "winner_seat": head,
            "detail": detail,
            "summary": self._summaryOf(record, rnd, ranks, partnerRank),
            "match_over": bool(over),
            "match_end_reason": self._match_end_reason,
        }
        self._settlement = settlement

        events = [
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
                "event.ace_result",
                {
                    "team_no": winTeam,
                    "ranks": ranks,
                    "passed": bool(record["passed_ace"]),
                    "ace_fail_count": int(record["ace_fail_count"]),
                    "reset": bool(record["ace_reset"]),
                },
                action="ace_result",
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

    def _summaryOf(self, record: dict, rnd: GuandanRound, ranks, partnerRank: int) -> str:
        rankNames = {1: "头游", 2: "二游", 3: "三游", 4: "末游"}
        parts = [f"第 {rnd.round_no} 局（打 {rankLabelOf(rnd.level)}）"]
        parts.append(
            f"{int(ranks[0]) + 1} 号头游、队友{rankNames.get(partnerRank, '末游')}，"
            f"升 {record['promote']} 级"
        )
        if record["passed_ace"]:
            parts.append("已过 A，本场结束")
        elif record["ace_reset"]:
            parts.append("三次打 A 不过，退回 2 重打")
        elif record["at_ace"]:
            parts.append(f"打 A 未过（第 {record['ace_fail_count']} 次），继续打 A")
        else:
            parts.append(f"下一局打 {rankLabelOf(self.session.levelInPlay())}")
        return "，".join(parts)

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
                "level": rnd.level,
                "first_lead": rnd.first_lead,
                "hands": {
                    str(seat): [card.id for card in hand]
                    for seat, hand in enumerate(rnd.hands)
                },
                "turn": rnd.turn,
                "trick_no": rnd.trick_no,
                "lead_seat": rnd.lead_seat,
                "lead_cards": [card.id for card in rnd.lead_cards],
                "plays": [
                    {"seat": play["seat"], "cards": [card.id for card in play["cards"]]}
                    for play in rnd.plays
                ],
                "passed": sorted(int(seat) for seat in rnd.passed),
                "played": {
                    str(seat): [card.id for card in cards]
                    for seat, cards in enumerate(rnd.played)
                },
                "ranks": list(rnd.ranks),
                "tribute": rnd.tribute.asView() if rnd.tribute else None,
                "tributed": [dict(item) for item in rnd.tributed],
                "returned": [dict(item) for item in rnd.returned],
                "reports": {str(seat): count for seat, count in rnd.reports.items()},
                "last_trick": rnd.last_trick,
            }
        return state
