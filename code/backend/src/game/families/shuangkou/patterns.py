"""升级(双扣) 的牌型识别（07 §1.5、§1.6）。

| 牌型 | 定义 |
| --- | --- |
| 单张 | 1 张 |
| 对子 | 2 张**同花色同点数**（主牌里的「一对小王」也是） |
| 拖拉机 | 同组内**牌力序相邻**的 2 组及以上对子；同级别可有多组（2 副 `AAAA+KKKK` = 4 组对子 = 8 张） |
| 甩牌 | 同花色（或全主牌）多组牌一次打出，须保证其余三家都管不住 |

组（`TrumpContext.group`）是「能不能连对」的唯一依据：

- 主牌全在主组 `T` 内，级牌按 07 §1.2 的主序与王相邻（`♠7♠7 + ♥7♥7` 合法）；
- 副牌按花色分组，**有主局级牌被抽走**，所以 `♠7♠7 + ♠8♠8` 在主花色里是
  两个不相邻的档位（7 已不在阶梯上），不构成拖拉机（07 §5.4 用例 1）；
- 无主局级牌仍是主牌（从副牌阶梯抽走），`♠7♠7 + ♠8♠8` 跨主/副组，不构成拖拉机（07 §5.4 用例 1b）。

「组内相邻」只看 `TrumpContext.index()` 相差 1，本模块不重复维护任何牌力表。
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "PATTERN_MIXED",
    "PATTERN_PAIR",
    "PATTERN_SINGLE",
    "PATTERN_THROW",
    "PATTERN_TRACTOR",
    "Pattern",
    "components",
    "isLeadPattern",
    "isPair",
    "isTractor",
    "labelOf",
    "pairGroups",
    "patternOf",
    "smallestComponent",
]

PATTERN_SINGLE = "single"
PATTERN_PAIR = "pair"
PATTERN_TRACTOR = "tractor"
PATTERN_THROW = "throw"
# 不同组的牌混在一起：只能当「垫牌」，不能当领出牌型
PATTERN_MIXED = "mixed"

_LEAD_KINDS = (PATTERN_SINGLE, PATTERN_PAIR, PATTERN_TRACTOR, PATTERN_THROW)

_LABELS = {
    PATTERN_SINGLE: "单张",
    PATTERN_PAIR: "对子",
    PATTERN_TRACTOR: "拖拉机",
    PATTERN_THROW: "甩牌",
    PATTERN_MIXED: "垫牌",
}


@dataclass(frozen=True)
class Pattern:
    """一组牌的结构描述（纯数据，供 follow / trick / 事件使用）。"""

    kind: str
    count: int
    group: str
    is_trump: bool
    pairs: int
    top: int
    indices: tuple[int, ...] = ()
    mixed: bool = False

    @property
    def label(self) -> str:
        return _LABELS.get(self.kind, self.kind)

    def asDict(self) -> dict:
        return {
            "kind": self.kind,
            "count": self.count,
            "pairs": self.pairs,
            "group": self.group,
            "is_trump": bool(self.is_trump),
            "key_rank": self.top,
        }


def pairGroups(cards, trump) -> dict[str, list]:
    """按「同花色同点数」分组（`card.key` 为键），用于对子与拖拉机判定。"""
    groups: dict[str, list] = {}
    for card in cards:
        groups.setdefault(card.key, []).append(card)
    return groups


def _pairUnits(cards, trump) -> list[dict]:
    """把一组同键牌拆成对子单元：4 张同键 = 2 个对子单元。"""
    units: list[dict] = []
    for key, group in pairGroups(cards, trump).items():
        ordered = sorted(group, key=lambda card: card.deck)
        for start in range(0, len(ordered) - 1, 2):
            chunk = ordered[start:start + 2]
            units.append(
                {
                    "key": key,
                    "cards": chunk,
                    "index": trump.index(chunk[0]),
                    "power": trump.power(chunk[0]),
                }
            )
    return units


def components(cards, trump) -> list[dict]:
    """拆成对子 / 单张组件（甩牌最小组合、毙牌结构都读它）。"""
    result: list[dict] = []
    for key, group in pairGroups(cards, trump).items():
        ordered = sorted(group, key=lambda card: card.deck)
        cursor = 0
        while cursor + 1 < len(ordered):
            chunk = ordered[cursor:cursor + 2]
            result.append(
                {
                    "kind": PATTERN_PAIR,
                    "cards": chunk,
                    "key": key,
                    "index": trump.index(chunk[0]),
                    "power": trump.power(chunk[0]),
                }
            )
            cursor += 2
        if cursor < len(ordered):
            card = ordered[cursor]
            result.append(
                {
                    "kind": PATTERN_SINGLE,
                    "cards": [card],
                    "key": key,
                    "index": trump.index(card),
                    "power": trump.power(card),
                }
            )
    return result


def groupOf(cards, trump) -> str | None:
    """全组一致时返回组名，混组返回 `None`。"""
    if not cards:
        return None
    first = trump.group(cards[0])
    for card in cards[1:]:
        if trump.group(card) != first:
            return None
    return first


def isPair(cards, trump) -> bool:
    return len(cards) == 2 and cards[0].key == cards[1].key


def isTractor(cards, trump) -> bool:
    """拖拉机：全同组、至少 2 个对子、组内档位连续（07 §1.5）。"""
    if len(cards) < 4 or len(cards) % 2 != 0:
        return False
    if groupOf(cards, trump) is None:
        return False
    units = _pairUnits(cards, trump)
    if len(units) * 2 != len(cards):
        return False
    return _isConsecutive([unit["index"] for unit in units])


def _isConsecutive(indices) -> bool:
    """档位集合必须恰好是长度 ≥2 的连续整数区间（同档位可有多组对子）。"""
    values = sorted(set(int(item) for item in indices))
    if len(values) < 2:
        return False
    return values[-1] - values[0] == len(values) - 1


def patternOf(cards, trump) -> Pattern:
    """识别一组牌的结构（不做合法性判定，只描述「它是什么」）。"""
    cards = list(cards)
    count = len(cards)
    group = groupOf(cards, trump)
    if group is None:
        return Pattern(
            kind=PATTERN_MIXED,
            count=count,
            group="",
            is_trump=False,
            pairs=0,
            top=trump.top(cards),
            mixed=True,
        )

    is_trump = all(trump.isTrump(card) for card in cards)
    units = _pairUnits(cards, trump)
    pairs = len(units)
    indices = tuple(sorted(unit["index"] for unit in units))
    top = trump.top(cards)

    if count == 1:
        kind = PATTERN_SINGLE
    elif count == 2 and pairs == 1:
        kind = PATTERN_PAIR
    elif pairs * 2 == count and pairs >= 2 and _isConsecutive(indices):
        kind = PATTERN_TRACTOR
    else:
        kind = PATTERN_THROW

    return Pattern(
        kind=kind,
        count=count,
        group=group,
        is_trump=is_trump,
        pairs=pairs,
        top=top,
        indices=indices,
    )


def isLeadPattern(pattern: Pattern) -> bool:
    """领出只接受单张 / 对子 / 拖拉机 / 甩牌（混组只能垫牌）。"""
    return pattern.kind in _LEAD_KINDS


def labelOf(cards, trump) -> str:
    pattern = patternOf(cards, trump)
    return pattern.label


def smallestComponent(cards, trump) -> list:
    """甩牌被管住时强制改出的「最小一组合法牌」（07 §1.6 默认 strict 模式）。

    按组件牌力升序取第一个：`♠A♠K♠Q` 的最小组合是 `♠Q`（07 §5.4 用例 4）；
    有对子时，最小的对子（2 张）优先于同档位的单张。
    """
    units = components(cards, trump)
    if not units:
        return []
    units.sort(key=lambda unit: (unit["power"], 0 if unit["kind"] == PATTERN_PAIR else 1))
    return list(units[0]["cards"])
