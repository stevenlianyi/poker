"""掼蛋的逢人配求解（07 §3.5、§5.4 用例 11/12）。

红桃级牌（2 张）可替代**除大小王外**的任意牌：

- 不可替代王、不可与王凑成天王炸；
- 补同花顺时可充当所需花色（其本身是红桃）；
- 单独打出时视为普通级牌；
- 多解时按「能成立且最大」的牌型取解，并记录每张配牌代了什么（`declared`，
  由 `event.played.declared_wild` 落事件日志，07 §3.10）。

求解入口只有一个：`solve(cards, level)`。它返回 `GuandanPattern | None`，
「这组牌算什么」全部在这里判定，客户端不做任何本地推断（07 §3.5 硬约束）。
"""

from __future__ import annotations

from dataclasses import replace

from game.cards import cardKey, cardText, rankLabel
from game.families.guandan.compare import strengthKey
from game.families.guandan.patterns import (
    KIND_BOMB,
    KIND_CONSECUTIVE_PAIRS,
    KIND_FOUR_TWO,
    KIND_JOKER_BOMB,
    KIND_PAIR,
    KIND_SINGLE,
    KIND_STEEL_PLATE,
    KIND_STRAIGHT,
    KIND_STRAIGHT_FLUSH,
    KIND_TRIPLE,
    KIND_TRIPLE_ONE,
    KIND_TRIPLE_PAIR,
    MAX_BOMB,
    MIN_STRAIGHT,
    GuandanPattern,
    isJoker,
    isWildCard,
    levelRank,
    naturalRankOfSeq,
    powerRank,
    rankGroups,
    seqWindows,
)

__all__ = [
    "declaredText",
    "describe",
    "solve",
    "wildKeys",
]

_RANK_JOKER_BIG = 17
_RANK_JOKER_SMALL = 16
_JOKER_BOMB_KEY = 99


def solve(cards, level: int) -> GuandanPattern | None:
    """把一组牌判定成「能成立且最大」的牌型；不构成任何牌型返回 `None`。"""
    cards = [card for card in (cards or ())]
    count = len(cards)
    if count <= 0:
        return None
    level = int(level)
    wilds = [card for card in cards if isWildCard(card, level)]
    naturals = [card for card in cards if not isWildCard(card, level)]
    jokers = [card for card in naturals if isJoker(card)]
    plain = [card for card in naturals if not isJoker(card)]
    wildCount = len(wilds)

    if jokers:
        return _solveJoker(jokers, wildCount, count, level)

    found: list[GuandanPattern] = []
    groups = rankGroups(plain)

    if count == 1:
        rank = int(plain[0].rank) if plain else levelRank(level)
        found.append(
            _build(KIND_SINGLE, 1, powerRank(rank, level), rank, level, cards, wildCount)
        )

    # ---- 同点组：对子 / 三同张 / 炸弹（4–8 张）
    rank = _sameRank(plain)
    if rank is not None and 2 <= count <= MAX_BOMB and len(plain) <= count:
        if count == 2:
            kind = KIND_PAIR
        elif count == 3:
            kind = KIND_TRIPLE
        else:
            kind = KIND_BOMB
        found.append(
            _build(kind, count, powerRank(rank, level), rank, level, cards, wildCount)
        )
    elif not plain and wildCount == count == 2:
        # 两张逢人配：按一对级牌算（级牌档位最高，07 §3.5「视为普通级牌」）
        found.append(
            _build(
                KIND_PAIR,
                2,
                powerRank(levelRank(level), level),
                levelRank(level),
                level,
                cards,
                wildCount,
            )
        )

    # ---- 三带一（4 张，只比三张点数）
    if count == 4:
        for groupRank, group in groups.items():
            have = len(group)
            if have > 3:
                continue
            need = 3 - have
            if need < 0 or need > wildCount:
                continue
            rest = [card for card in plain if int(card.rank) != int(groupRank)]
            if len(rest) + (wildCount - need) != 1:
                continue
            found.append(
                _build(
                    KIND_TRIPLE_ONE,
                    4,
                    powerRank(groupRank, level),
                    groupRank,
                    level,
                    cards,
                    wildCount,
                    extraRank=int(rest[0].rank) if rest else 0,
                )
            )

    # ---- 三带二（5 张，只比三张点数；配牌补对子按更大者，07 §3.5）
    if count == 5:
        for groupRank, group in groups.items():
            have = len(group)
            if have > 3:
                continue
            need = 3 - have
            if need < 0 or need > wildCount:
                continue
            rest = [card for card in plain if int(card.rank) != int(groupRank)]
            wildLeft = wildCount - need
            pairRank = _pairRank(rest, wildLeft, level)
            if pairRank is None or int(pairRank) == int(groupRank):
                continue
            found.append(
                _build(
                    KIND_TRIPLE_PAIR,
                    5,
                    powerRank(groupRank, level),
                    groupRank,
                    level,
                    cards,
                    wildCount,
                    extraRank=int(pairRank),
                )
            )

    # ---- 四带二（6 张，两张配牌任意；普通牌型不是炸弹）
    if count == 6:
        for groupRank, group in groups.items():
            have = len(group)
            if have > 4:
                continue
            need = 4 - have
            if need < 0 or need > wildCount:
                continue
            rest = [card for card in plain if int(card.rank) != int(groupRank)]
            if len(rest) + (wildCount - need) != 2:
                continue
            found.append(
                _build(
                    KIND_FOUR_TWO,
                    6,
                    powerRank(groupRank, level),
                    groupRank,
                    level,
                    cards,
                    wildCount,
                )
            )

    # ---- 顺子与同花顺：竞技规则固定恰好 5 张（同花顺可充当所需花色）
    if count == MIN_STRAIGHT:
        for window in seqWindows(MIN_STRAIGHT):
            ranks = [naturalRankOfSeq(value) for value in window]
            if _matchRanks(plain, wildCount, ranks) is not None:
                found.append(
                    _build(
                        KIND_STRAIGHT,
                        count,
                        window[-1],
                        0,
                        level,
                        cards,
                        wildCount,
                        sequence=tuple(ranks),
                    )
                )
        suits = {card.suit for card in plain}
        if len(suits) <= 1 and suits:
            suit = next(iter(suits))
            for window in seqWindows(MIN_STRAIGHT):
                ranks = [naturalRankOfSeq(value) for value in window]
                if _matchRanks(plain, wildCount, ranks, suit) is not None:
                    found.append(
                        _build(
                            KIND_STRAIGHT_FLUSH,
                            count,
                            window[-1],
                            0,
                            level,
                            cards,
                            wildCount,
                            sequence=tuple(ranks),
                            flushSuit=suit,
                        )
                    )

    # ---- 连对（恰好 3 对）与钢板（恰好 2 组三张）
    if count == 6:
        for window in seqWindows(3):
            ranks = []
            for value in window:
                ranks.extend([naturalRankOfSeq(value)] * 2)
            if _matchRanks(plain, wildCount, ranks) is not None:
                found.append(
                    _build(
                        KIND_CONSECUTIVE_PAIRS,
                        6,
                        window[-1],
                        0,
                        level,
                        cards,
                        wildCount,
                        sequence=tuple(ranks),
                    )
                )
        for window in seqWindows(2):
            ranks = []
            for value in window:
                ranks.extend([naturalRankOfSeq(value)] * 3)
            if _matchRanks(plain, wildCount, ranks) is not None:
                found.append(
                    _build(
                        KIND_STEEL_PLATE,
                        6,
                        window[-1],
                        0,
                        level,
                        cards,
                        wildCount,
                        sequence=tuple(ranks),
                    )
                )

    if not found:
        return None
    return max(found, key=strengthKey)


def describe(pattern: GuandanPattern | None) -> str:
    return pattern.describe() if pattern is not None else ""


def declaredText(declared) -> str:
    """逢人配播报文案：`红桃10 作 黑桃9、红桃10 作 9`（07 §3.5「系统播报所代牌」）。"""
    parts = []
    for item in declared or ():
        key = str(item.get("card") or "")
        asLabel = str(item.get("as_label") or "配牌")
        parts.append(f"{cardText(key)} 作 {asLabel}")
    return "、".join(parts)


def wildKeys(cards, level: int) -> list[str]:
    """这组牌里的逢人配牌键（`H10`），供前端角标比对。"""
    keys: list[str] = []
    for card in cards or ():
        if isWildCard(card, level):
            keys.append(card.key)
    return keys


# ---------------------------------------------------------------- 内部


def _solveJoker(jokers, wildCount: int, count: int, level: int) -> GuandanPattern | None:
    """含王的选牌：只有「单张」「同点对子」「天王炸」，配牌一概不可参与（07 §3.5）。"""
    if wildCount:
        return None
    ranks = [int(card.rank) for card in jokers]
    if count == 1:
        return GuandanPattern(
            kind=KIND_SINGLE,
            count=1,
            key_rank=powerRank(ranks[0], level),
            natural_rank=ranks[0],
        )
    if count == 2 and len(ranks) == 2 and ranks[0] == ranks[1]:
        return GuandanPattern(
            kind=KIND_PAIR,
            count=2,
            key_rank=powerRank(ranks[0], level),
            natural_rank=ranks[0],
        )
    if (
        count == 4
        and len(ranks) == 4
        and ranks.count(_RANK_JOKER_BIG) == 2
        and ranks.count(_RANK_JOKER_SMALL) == 2
    ):
        return GuandanPattern(
            kind=KIND_JOKER_BOMB,
            count=4,
            key_rank=_JOKER_BOMB_KEY,
        )
    return None


def _sameRank(plain) -> int | None:
    if not plain:
        return None
    rank = int(plain[0].rank)
    for card in plain[1:]:
        if int(card.rank) != rank:
            return None
    return rank


def _pairRank(rest, wildLeft: int, level: int):
    """剩下 2 张牌里能不能凑出一对（返回点数，凑不出返回 `None`）。"""
    if len(rest) == 2 and wildLeft == 0:
        if int(rest[0].rank) == int(rest[1].rank):
            return int(rest[0].rank)
        return None
    if len(rest) == 1 and wildLeft == 1:
        return int(rest[0].rank)
    if len(rest) == 0 and wildLeft == 2:
        return levelRank(level)
    return None


def _matchRanks(plain, wildCount: int, ranks, suit: str | None = None):
    """按 `ranks`（可重复）逐个消耗自然牌，返回需要配牌补的点数；不成立返回 `None`。"""
    pool: dict[int, list] = {}
    for card in plain:
        if suit is not None and card.suit != suit:
            return None
        pool.setdefault(int(card.rank), []).append(card)
    missing: list[int] = []
    for rank in ranks:
        bucket = pool.get(int(rank))
        if bucket:
            bucket.pop()
        else:
            missing.append(int(rank))
    if any(pool.values()):
        return None
    if len(missing) != int(wildCount):
        return None
    return missing


def _build(kind, count, keyRank, naturalRank, level, cards, wildCount,
           sequence=(), flushSuit=None, extraRank=0) -> GuandanPattern:
    pattern = GuandanPattern(
        kind=kind,
        count=int(count),
        key_rank=int(keyRank),
        natural_rank=int(naturalRank),
        extra_rank=int(extraRank),
        sequence=tuple(sequence),
        flush_suit=flushSuit,
        wild_count=int(wildCount),
    )
    if not wildCount:
        return pattern
    return replace(pattern, declared=tuple(_declare(cards, pattern, level)))


def _requirements(pattern: GuandanPattern) -> list[tuple[int | None, str | None]]:
    """牌型需要的「点数 + 花色」清单（花色为 `None` 表示任意）。"""
    kind = pattern.kind
    natural = int(pattern.natural_rank)
    if kind in (KIND_PAIR, KIND_TRIPLE, KIND_BOMB):
        return [(natural, None)] * int(pattern.count)
    if kind == KIND_TRIPLE_ONE:
        return [(natural, None)] * 3 + [(int(pattern.extra_rank) or None, None)]
    if kind == KIND_TRIPLE_PAIR:
        return [(natural, None)] * 3 + [(int(pattern.extra_rank) or None, None)] * 2
    if kind == KIND_FOUR_TWO:
        return [(natural, None)] * 4 + [(None, None)] * 2
    if kind in (KIND_STRAIGHT, KIND_STRAIGHT_FLUSH, KIND_CONSECUTIVE_PAIRS, KIND_STEEL_PLATE):
        suit = pattern.flush_suit if kind == KIND_STRAIGHT_FLUSH else None
        return [(int(rank), suit) for rank in pattern.sequence]
    return []


def _declare(cards, pattern: GuandanPattern, level: int) -> list[dict]:
    """逐张给出逢人配代了什么（顺序与 `declared` 一致）。"""
    wilds = [card for card in cards if isWildCard(card, level)]
    if not wilds:
        return []
    if all(isWildCard(card, level) for card in cards):
        # 全配牌：它们本身就是级牌，不需要声明「代什么」
        return []
    required = _requirements(pattern)
    used: set[str] = set()
    slots: list[tuple[int | None, str | None]] = []
    for rank, suit in required:
        hit = None
        for card in cards:
            if card.id in used or isWildCard(card, level):
                continue
            if rank is not None and int(card.rank) != int(rank):
                continue
            if suit is not None and card.suit != suit:
                continue
            hit = card
            break
        if hit is None:
            slots.append((rank, suit))
        else:
            used.add(hit.id)
    declared = []
    for index, card in enumerate(wilds):
        rank, suit = slots[index] if index < len(slots) else (None, None)
        declared.append(
            {
                "card": card.id,
                "as_rank": rank,
                "as_suit": suit,
                "as_label": _targetLabel(rank, suit),
            }
        )
    return declared


def _targetLabel(rank, suit) -> str:
    """所代牌的中文叫法（`S9` → `黑桃9`，只给点数时给 `9`）。"""
    if rank is None:
        return "配牌"
    if not suit:
        return rankLabel(int(rank))
    return cardText(cardKey(str(suit), int(rank)))
