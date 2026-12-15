"""升级(双扣) 的跟牌、毙牌与甩牌校验（07 §1.6、§1.11）。

五条硬规则（全部落在本模块，引擎只调用）：

1. **有牌必跟**：领出组 G（花色或主牌组），手里有 G 必须跟 G；若 G 不足应出张数
   （部分缺门），先跟完手中全部 G，不足部分用任意副牌垫足（垫牌视为最小）。
2. **对子必跟对**：领出含 `k` 个对子时，跟牌至少凑出 `min(k, 手里 G 的对子数, 张数/2)` 个对子
   （07 §5.4 用例 35：8 张 `AAAA+KKKK` 必须出满 8 张，不能只出 4 张的 `66+77`）。
3. **拖拉机按总张数对齐**：只要求总张数一致，不要求每组张数一致
   （07 §5.4 用例 34：领 `主7对+副7对`，跟家 `AA+KK` 必须跟）。
4. **毙牌结构**：全部为主牌、总张数不少于领出、**对子数不少于领出** 才是「毙牌」，
   才能赢墩（07 §5.4 用例 2 合法）。**完全缺门时结构不足的全主牌不算毙牌，
   改按垫牌处理：合法、视为最小、不能赢**（Steven 2026-12-15 定稿）——
   例如领出一对方片、手里只有主牌时，垫两张主牌或「一张主牌 + 一张副牌」都允许。
   无主局主牌 = 王 + 级牌，级牌对与王对都能毙，仍是同一套判定的自然结果（07 §1.6 表）。
   **完全缺门时任意同张数组合都合法**，因此枚举另给一条「任选 N 张」动作
   （`cards=[]` + `count=N`），避免前端只能从有限候选里选牌（Steven 2026-12-15 定稿）。
5. **甩牌被管住**：默认 strict —— 强制改出其中最小的一组合法牌并记违规（07 §1.6）。

`validateLead()` 返回 `{"cards", "corrected", "reason", "pattern"}`：`corrected=True`
时调用方必须用返回的 `cards` 落事件（甩牌被管住后按改小的张数计抠底，07 §1.8 边界）。
"""

from __future__ import annotations

from itertools import combinations

from game.base import EngineError
from game.cards import cardText, cardsText
from game.families.shuangkou.patterns import (
    PATTERN_PAIR,
    PATTERN_SINGLE,
    PATTERN_THROW,
    PATTERN_TRACTOR,
    Pattern,
    components,
    isLeadPattern,
    pairGroups,
    patternOf,
    smallestComponent,
)
from game.families.shuangkou.trump import GROUP_TRUMP

__all__ = [
    "LEGAL_LIMIT",
    "enumerateFollows",
    "enumerateLeads",
    "leadOf",
    "validateFollow",
    "validateLead",
]

# `legal_actions` 枚举上限：服务端校验才是权威（04 §9.6），这里只给可点的候选
LEGAL_LIMIT = 200

# 组合枚举上限：25 张手里凑 8 张的组合数过大，超过就只给「最小合法」+ 前 N 组
_COMBO_LIMIT = 60


def leadOf(cards, trump) -> dict:
    """当前轮的领出（跟牌与比较都读这一份）。"""
    return {"cards": list(cards), "pattern": patternOf(cards, trump)}


# ---------------------------------------------------------------- 内部工具


def _groupCards(cards, group: str, trump) -> list:
    return [card for card in cards if trump.group(card) == group]


def _pairUnits(cards, trump) -> list[dict]:
    """同键两两成对，按牌力升序。"""
    units: list[dict] = []
    for key, group in pairGroups(cards, trump).items():
        ordered = sorted(group, key=lambda card: card.deck)
        for start in range(0, len(ordered) - 1, 2):
            chunk = ordered[start:start + 2]
            units.append({"cards": chunk, "power": trump.power(chunk[0])})
    units.sort(key=lambda unit: unit["power"])
    return units


def _sortByPower(cards, trump) -> list:
    return sorted(cards, key=lambda card: (trump.power(card), card.deck))


def _handIDs(cards) -> set[str]:
    return {card.id for card in cards}


def _checkOwnership(hand, cards) -> None:
    handIDs = _handIDs(hand)
    for card in cards:
        if card.id not in handIDs:
            raise EngineError("NOT_IN_HAND", f"{cardText(card.id)} 不在你的手牌中")
    if len({card.id for card in cards}) != len(cards):
        raise EngineError("ILLEGAL_PLAY", "同一张牌不能出两次")


def _requiredPairs(leadPairs: int, availablePairs: int, count: int) -> int:
    return max(0, min(int(leadPairs), int(availablePairs), int(count) // 2))


# ---------------------------------------------------------------- 甩牌被管住


def _componentBeaten(component: dict, hand, group: str, trump) -> bool:
    """对手手里有没有同组、同结构且更大的牌。"""
    pool = _groupCards(hand, group, trump)
    if not pool:
        return False
    if component["kind"] == PATTERN_PAIR:
        return any(
            unit["power"] > component["power"] for unit in _pairUnits(pool, trump)
        )
    return any(trump.power(card) > component["power"] for card in pool)


def throwBeaten(cards, trump, otherHands) -> dict:
    """甩牌是否被其余三家管住（07 §1.6「必须保证其余三家都管不住」）。

    判定两条：① 有人能跟出更大的同组组件；② 甩的是副牌且有人缺门、手上主牌够毙。
    """
    pattern = patternOf(cards, trump)
    group = pattern.group
    units = components(cards, trump)
    for hand in otherHands or ():
        pool = _groupCards(hand, group, trump)
        if pool:
            for unit in units:
                if _componentBeaten(unit, hand, group, trump):
                    return {"beaten": True, "seat_group": group, "reason": "component"}
        elif not pattern.is_trump:
            trumps = _groupCards(hand, GROUP_TRUMP, trump)
            if len(trumps) >= pattern.count:
                return {"beaten": True, "seat_group": group, "reason": "ruff"}
    return {"beaten": False, "seat_group": group, "reason": ""}


# ---------------------------------------------------------------- 领出


def validateLead(hand, cards, trump, otherHands=None, sweepStrict: bool = True) -> dict:
    """校验领出；不合法抛 `EngineError`，甩牌被管住时返回改小的牌。"""
    if not cards:
        raise EngineError("WRONG_CARD_COUNT", "没有选择要出的牌")
    _checkOwnership(hand, cards)
    pattern = patternOf(cards, trump)
    if not isLeadPattern(pattern):
        raise EngineError("ILLEGAL_PLAY", "领出只能是单张、对子、拖拉机或甩牌")

    if pattern.kind != PATTERN_THROW:
        return {"cards": list(cards), "corrected": False, "reason": "", "pattern": pattern}

    result = throwBeaten(cards, trump, otherHands)
    if not result["beaten"]:
        return {"cards": list(cards), "corrected": False, "reason": "", "pattern": pattern}
    if not sweepStrict:
        raise EngineError("ILLEGAL_PLAY", "甩牌被管住：其余三家有更大的牌")
    forced = smallestComponent(cards, trump)
    return {
        "cards": forced,
        "corrected": True,
        "reason": "甩牌被管住，已按规则改出最小一组合法牌",
        "pattern": patternOf(forced, trump),
    }


# ---------------------------------------------------------------- 跟牌


def validateFollow(hand, cards, lead: dict, trump) -> None:
    """校验跟牌 / 毙牌 / 垫牌；不合法抛 `EngineError`。"""
    if not cards:
        raise EngineError("WRONG_CARD_COUNT", "没有选择要出的牌")
    _checkOwnership(hand, cards)

    leadPattern: Pattern = lead["pattern"]
    leadCards = list(lead["cards"])
    expected = min(len(leadCards), len(hand))
    if len(cards) != expected:
        raise EngineError("WRONG_CARD_COUNT", f"本轮每人出 {expected} 张")

    group = leadPattern.group
    pool = _groupCards(hand, group, trump)
    played = patternOf(cards, trump)

    if pool:
        if len(pool) >= expected:
            # ① 有牌必跟：必须全部是领出组的牌
            if any(trump.group(card) != group for card in cards):
                raise EngineError(
                    "ILLEGAL_PLAY",
                    f"手里有{_groupName(group, trump)}，必须跟同组牌",
                )
            need = _requiredPairs(leadPattern.pairs, len(_pairUnits(pool, trump)), expected)
            if played.pairs < need:
                raise EngineError(
                    "ILLEGAL_PLAY",
                    f"领出有 {leadPattern.pairs} 个对子，至少跟出 {need} 个对子",
                )
            return
        # ② 部分缺门：先跟出手中全部该组牌，其余用任意副牌补足（垫牌视为最小）
        playedIDs = {card.id for card in cards}
        if any(card.id not in playedIDs for card in pool):
            raise EngineError(
                "ILLEGAL_PLAY",
                f"手里有{_groupName(group, trump)}，必须先跟出全部该组牌",
            )
        need = _requiredPairs(leadPattern.pairs, len(_pairUnits(pool, trump)), expected)
        groupPlayed = [card for card in cards if trump.group(card) == group]
        if len(_pairUnits(groupPlayed, trump)) < need:
            raise EngineError(
                "ILLEGAL_PLAY",
                f"领出有 {leadPattern.pairs} 个对子，至少跟出 {need} 个对子",
            )
        return

    # ③ 完全缺门：垫牌或毙牌，二者都合法。
    # 只有「全主牌 + 张数不少于领出 + 对子数不少于领出」才构成毙牌、才能赢墩
    # （07 §1.6）。结构不足的全主牌不再被拒，而是按垫牌处理：视为最小、不能赢
    # （trick.beats 已按对子数/张数判其压不过领出）。这样缺门且手里只有主牌时，
    # 垫两张主牌、或「一张主牌 + 一张副牌」都能出（Steven 2026-12-15 定稿）。
    return


def _groupName(group: str, trump) -> str:
    if group == GROUP_TRUMP:
        return "主牌"
    return f"{group} 花色" if group in ("S", "H", "C", "D") else "该组牌"


# ---------------------------------------------------------------- 合法动作枚举


def _leadCandidates(hand, trump) -> list[dict]:
    """单张 / 对子 / 拖拉机（不含甩牌，甩牌要看其余三家的手牌）。"""
    options: list[dict] = []
    for card in _sortByPower(hand, trump):
        options.append({"cards": [card], "kind": PATTERN_SINGLE})
    for key, group in pairGroups(hand, trump).items():
        ordered = sorted(group, key=lambda card: card.deck)
        if len(ordered) >= 2:
            options.append({"cards": ordered[:2], "kind": PATTERN_PAIR})
    options.extend(_tractorCandidates(hand, trump))
    return options


def _tractorCandidates(hand, trump) -> list[dict]:
    """同组内按档位连续的若干对子：长度 2..4 组，覆盖常见拖拉机。"""
    byGroup: dict[str, list[dict]] = {}
    for key, group in pairGroups(hand, trump).items():
        ordered = sorted(group, key=lambda card: card.deck)
        for start in range(0, len(ordered) - 1, 2):
            chunk = ordered[start:start + 2]
            byGroup.setdefault(trump.group(chunk[0]), []).append(
                {"cards": chunk, "index": trump.index(chunk[0]), "power": trump.power(chunk[0])}
            )
    options: list[dict] = []
    for group in byGroup.values():
        group.sort(key=lambda unit: unit["index"])
        for start in range(len(group)):
            run = [group[start]]
            for nxt in group[start + 1:]:
                if nxt["index"] == run[-1]["index"] + 1:
                    run.append(nxt)
                elif nxt["index"] == run[-1]["index"]:
                    continue
                else:
                    break
            for length in range(2, min(len(run), 4) + 1):
                cards = [card for unit in run[:length] for card in unit["cards"]]
                if patternOf(cards, trump).kind == PATTERN_TRACTOR:
                    options.append({"cards": cards, "kind": PATTERN_TRACTOR})
    return options


def _throwCandidates(hand, trump, otherHands) -> list[dict]:
    """甩牌候选：只在「其余三家管不住」时才给出（07 §1.6）。"""
    options: list[dict] = []
    byGroup: dict[str, list] = {}
    for card in hand:
        byGroup.setdefault(trump.group(card), []).append(card)
    for group, cards in byGroup.items():
        if len(cards) < 2:
            continue
        for size in range(len(cards), 1, -1):
            picked = _sortByPower(cards, trump)[:size]
            pattern = patternOf(picked, trump)
            if pattern.kind != PATTERN_THROW:
                continue
            if throwBeaten(picked, trump, otherHands)["beaten"]:
                continue
            options.append({"cards": picked, "kind": PATTERN_THROW})
            break
    return options


def _label(kind: str, cards, trump) -> str:
    keys = cardsText(cards)
    if kind == PATTERN_SINGLE:
        return f"出 {keys}"
    if kind == PATTERN_PAIR:
        return f"出一对 {keys}"
    if kind == PATTERN_TRACTOR:
        return f"出拖拉机 {keys}"
    return f"甩牌 {keys}"


def enumerateLeads(hand, trump, otherHands=None, limit: int = LEGAL_LIMIT) -> list[dict]:
    """领出候选：单张 / 对子 / 拖拉机 / （可管住时）甩牌。"""
    options = _leadCandidates(hand, trump)
    if otherHands:
        options.extend(_throwCandidates(hand, trump, otherHands))
    result = []
    for option in options:
        result.append(
            {
                "cards": list(option["cards"]),
                "kind": option["kind"],
                "label": _label(option["kind"], option["cards"], trump),
            }
        )
    # 甩牌组合数不可穷举：额外给一条「任选」动作，前端允许提交任意选择，
    # 由服务端 validateLead 判定牌型；被管住时按 strict 规则自动改出最小组合
    # （如领出 A♠K♠ 被 A♠ 管住 → 自动出 K♠，07 §1.6；Steven 2026-12-15 定稿）。
    groupCounts: dict[str, int] = {}
    for card in hand:
        groupCounts[trump.group(card)] = groupCounts.get(trump.group(card), 0) + 1
    openOption = []
    if any(count >= 2 for count in groupCounts.values()):
        openOption = [
            {"cards": [], "kind": PATTERN_THROW, "label": "出牌", "open": True}
        ]
    return result[:limit] + openOption


def _minimalFollow(hand, pool, expected: int, need: int, trump) -> list:
    """最小合法跟牌：先凑够对子（取最小），再用最小的牌补满张数。"""
    chosen: list = []
    for unit in _pairUnits(pool, trump):
        if len(chosen) // 2 >= need:
            break
        chosen.extend(unit["cards"])
    used = {card.id for card in chosen}
    for card in _sortByPower(pool, trump):
        if len(chosen) >= expected:
            break
        if card.id in used:
            continue
        chosen.append(card)
        used.add(card.id)
    for card in _sortByPower(hand, trump):
        if len(chosen) >= expected:
            break
        if card.id in used:
            continue
        chosen.append(card)
        used.add(card.id)
    return chosen[:expected]


def _minimalRuff(hand, expected: int, need: int, trump) -> list:
    """最小毙牌：全主牌、对子数达标、张数对齐。"""
    trumps = _sortByPower(_groupCards(hand, GROUP_TRUMP, trump), trump)
    if len(trumps) < expected:
        return []
    chosen: list = []
    for unit in _pairUnits(trumps, trump):
        if len(chosen) // 2 >= need:
            break
        chosen.extend(unit["cards"])
    used = {card.id for card in chosen}
    for card in trumps:
        if len(chosen) >= expected:
            break
        if card.id in used:
            continue
        chosen.append(card)
        used.add(card.id)
    return chosen[:expected]


def _isRuff(cards, leadPattern: Pattern, trump) -> bool:
    """全主牌且结构达标（张数、对子数都不少于领出）才算毙牌；否则是垫牌。"""
    played = patternOf(cards, trump)
    return (
        played.is_trump
        and played.count >= leadPattern.count
        and played.pairs >= leadPattern.pairs
    )


def enumerateFollows(hand, lead: dict, trump, limit: int = LEGAL_LIMIT) -> list[dict]:
    """跟牌候选：最小合法 + 按牌力升序的前若干组合，全部过一遍 `validateFollow`。"""
    leadPattern: Pattern = lead["pattern"]
    expected = min(len(lead["cards"]), len(hand))
    if expected <= 0:
        return []
    group = leadPattern.group
    pool = _groupCards(hand, group, trump)
    partial = bool(pool) and len(pool) < expected
    need = 0
    if pool:
        need = _requiredPairs(leadPattern.pairs, len(_pairUnits(pool, trump)), expected)

    raw: list[list] = []
    if partial:
        # 部分缺门：必须先出全部该组牌，再从未含该组的手牌里补足张数
        minimal = _minimalFollow(hand, pool, expected, need, trump)
        if minimal:
            raw.append(minimal)
        poolIDs = {card.id for card in pool}
        rest = [card for card in hand if card.id not in poolIDs]
        for index, combo in enumerate(
            combinations(_sortByPower(rest, trump), expected - len(pool))
        ):
            if index >= _COMBO_LIMIT:
                break
            raw.append(list(pool) + list(combo))
    else:
        source = pool if pool else list(hand)
        minimal = _minimalFollow(hand, source, expected, need, trump)
        if minimal:
            raw.append(minimal)
        if not pool:
            ruff = _minimalRuff(hand, expected, leadPattern.pairs, trump)
            if ruff:
                raw.append(ruff)
        ordered = _sortByPower(source, trump)
        for index, combo in enumerate(combinations(ordered, expected)):
            if index >= _COMBO_LIMIT:
                break
            raw.append(list(combo))

    result: list[dict] = []
    seen: set[tuple[str, ...]] = set()
    for cards in raw:
        key = tuple(sorted(card.id for card in cards))
        if key in seen:
            continue
        try:
            validateFollow(hand, cards, lead, trump)
        except EngineError:
            continue
        seen.add(key)
        kind = (
            "ruff" if (not pool and _isRuff(cards, leadPattern, trump))
            else ("follow" if pool else "discard")
        )
        keys = cardsText(cards)
        label = f"毙 {keys}" if kind == "ruff" else (f"跟 {keys}" if kind == "follow" else f"垫 {keys}")
        result.append({"cards": cards, "kind": kind, "label": label})
        if len(result) >= limit:
            break
    if not pool:
        # 完全缺门：任意 N 张都合法（垫牌，或结构够时的毙牌），不受上面的候选上限限制。
        # 前端据此放开整个手牌的选择，提交后仍由 validateFollow 判定实际牌型与胜负。
        result.append(
            {
                "cards": [],
                "kind": "discard",
                "label": f"出牌（任选 {expected} 张）",
                "count": expected,
                "open": True,
            }
        )
    return result
