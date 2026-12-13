"""掼蛋的领出/跟牌枚举与校验（07 §3.3、§3.4、§3.10）。

两类入口：

- `validateLead` / `validateFollow`：服务端判定（非法动作抛 `EngineError`）；
- `enumerateLeads` / `enumerateFollows`：给 `legal.actions` 的候选组合，
  前端只做集合比对、不做规则推断（05 §4.5.4）。

候选一律以「具体牌实例 + `solve()` 解出的牌型」给出：枚举器只负责凑牌，
「算什么牌型」永远由 `wild.solve()` 说了算，避免两套判定漂移。
"""

from __future__ import annotations

from game.base import EngineError
from game.cards import SUITS
from game.families.guandan.compare import canFollow
from game.families.guandan.patterns import (
    MAX_BOMB,
    MIN_STRAIGHT,
    isJoker,
    isWildCard,
    naturalRankOfSeq,
    rankGroups,
    seqWindows,
)
from game.families.guandan.wild import solve

__all__ = [
    "LEGAL_LIMIT",
    "enumerateFollows",
    "enumerateLeads",
    "validateFollow",
    "validateLead",
]

LEGAL_LIMIT = 240
_PAIR_SIZES = (2, 3)
_MAX_SEQ_LENGTH = 13


def validateLead(hand, cards, level: int):
    """领出校验：必须构成 12 种牌型之一。"""
    del hand  # 归属校验由引擎做（`NOT_IN_HAND`）
    pattern = solve(cards, level)
    if pattern is None:
        raise EngineError("ILLEGAL_PLAY", "这组牌不构成合法牌型")
    return pattern


def validateFollow(hand, cards, lead: dict, level: int):
    """跟牌校验：压过领出才合法（普通牌型同型同张数，炸弹按层级）。"""
    del hand
    pattern = solve(cards, level)
    if pattern is None:
        raise EngineError("ILLEGAL_PLAY", "这组牌不构成合法牌型")
    leadPattern = (lead or {}).get("pattern")
    if leadPattern is not None and not canFollow(leadPattern, pattern):
        raise EngineError("ILLEGAL_PLAY", "压不住上家，换一手牌或过")
    return pattern


def enumerateLeads(hand, level: int, limit: int = LEGAL_LIMIT) -> list[dict]:
    """领出候选（单/对/三/三带一/三带二/四带二/顺子/同花顺/连对/钢板/炸弹/天王炸）。"""
    cards = list(hand or ())
    if not cards:
        return []
    wilds = [card for card in cards if isWildCard(card, level)]
    plain = [card for card in cards if not isWildCard(card, level)]
    jokers = [card for card in plain if isJoker(card)]
    groups = rankGroups([card for card in plain if not isJoker(card)])

    results: list[dict] = []
    seen: set[tuple] = set()

    def push(selection) -> None:
        selection = list(selection or ())
        if not selection:
            return
        key = tuple(sorted(card.id for card in selection))
        if key in seen:
            return
        seen.add(key)
        pattern = solve(selection, level)
        if pattern is None:
            return
        results.append({"cards": selection, "pattern": pattern})

    for card in cards:
        push([card])

    for group in groups.values():
        for size in _PAIR_SIZES:
            push(_fillGroup(group, wilds, size))
        for size in range(4, min(MAX_BOMB, len(group) + len(wilds)) + 1):
            push(_fillGroup(group, wilds, size))

    for rank in (16, 17):
        bucket = [card for card in jokers if int(card.rank) == rank]
        if len(bucket) >= 2:
            push(bucket[:2])
    if len(jokers) == 4:
        push(jokers)

    for group in groups.values():
        core3 = _fillGroup(group, wilds, 3)
        if core3:
            used = {card.id for card in core3}
            rest = [card for card in cards if card.id not in used]
            if rest:
                push(core3 + [rest[0]])
            pair = _lowestPair(rest, level)
            if pair:
                push(core3 + pair)
        core4 = _fillGroup(group, wilds, 4)
        if core4:
            used = {card.id for card in core4}
            rest = [card for card in cards if card.id not in used]
            if len(rest) >= 2:
                push(core4 + rest[:2])

    maxLength = min(_MAX_SEQ_LENGTH, len(cards))
    for size in range(MIN_STRAIGHT, maxLength + 1):
        for window in seqWindows(size):
            ranks = [naturalRankOfSeq(value) for value in window]
            push(_pickSequence(cards, level, ranks))
            for suit in SUITS:
                push(_pickSequence(cards, level, ranks, suit))

    for windowLength, multiplicity in ((3, 2), (2, 3)):
        for window in seqWindows(windowLength):
            ranks = []
            for value in window:
                ranks.extend([naturalRankOfSeq(value)] * multiplicity)
            push(_pickSequence(cards, level, ranks))

    return results[:limit]


def enumerateFollows(hand, lead: dict, level: int, limit: int = LEGAL_LIMIT) -> list[dict]:
    """跟牌候选：从领出候选里筛出压得住的组合（含炸弹与同花顺）。"""
    leadPattern = (lead or {}).get("pattern")
    if leadPattern is None:
        return enumerateLeads(hand, level, limit)
    result: list[dict] = []
    for option in enumerateLeads(hand, level, LEGAL_LIMIT * 2):
        if not canFollow(leadPattern, option["pattern"]):
            continue
        result.append(option)
        if len(result) >= limit:
            break
    return result


# ---------------------------------------------------------------- 内部


def _fillGroup(group, wilds, size: int):
    """从同一字号的牌里取 `size` 张，不够用逢人配补。"""
    if size <= 0:
        return None
    have = list(group)[:size]
    need = size - len(have)
    if need < 0 or need > len(wilds):
        return None
    return have + list(wilds)[:need]


def _lowestPair(rest, level: int):
    """`rest` 里最小的一个对子（含用一张逢人配补对）。"""
    if not rest:
        return None
    wilds = [card for card in rest if isWildCard(card, level)]
    groups = rankGroups([card for card in rest if not isWildCard(card, level) and not isJoker(card)])
    for rank in sorted(groups, key=lambda item: _power(item, level)):
        bucket = groups[rank]
        if len(bucket) >= 2:
            return bucket[:2]
    if wilds and groups:
        rank = min(groups, key=lambda item: _power(item, level))
        return [groups[rank][0], wilds[0]]
    if len(wilds) >= 2:
        return wilds[:2]
    return None


def _power(rank: int, level: int) -> int:
    from game.families.guandan.patterns import powerRank

    return powerRank(rank, level)


def _pickSequence(cards, level: int, ranks, suit: str | None = None):
    """按 `ranks`（可重复）凑牌，缺口用逢人配补；凑不齐返回 `None`。"""
    pool: dict[int, list] = {}
    wilds = []
    for card in cards:
        if isWildCard(card, level):
            wilds.append(card)
            continue
        if isJoker(card):
            continue
        if suit is not None and card.suit != suit:
            continue
        pool.setdefault(int(card.rank), []).append(card)
    selection = []
    missing = 0
    for rank in ranks:
        bucket = pool.get(int(rank))
        if bucket:
            selection.append(bucket.pop())
        else:
            missing += 1
    if missing > len(wilds):
        return None
    selection.extend(wilds[:missing])
    return selection or None
