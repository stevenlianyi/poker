"""升级(双扣) 的一轮胜负比较（07 §1.5 末段、§1.6 盖毙）。

比较口径：

- **只有同组或毙牌能赢**：领出花色 F 时，跟 F 的牌互相比；全主牌可以毙；其余垫牌不参与。
- **结构不足视为最小**：跟牌的对子数少于领出（「无对才可跟单」）时不能赢。
- **逐组按牌力序比较**：把每手牌按牌力降序排成向量，从最大一组开始比，
  先出现更大者胜；主序列完全相同时，张数多者胜（毙牌可以多、不可少）。
- **同型同点先出为大**：`beats()` 只在严格更大时返回 True，相等保持原赢家。
"""

from __future__ import annotations

from game.families.shuangkou.patterns import patternOf

__all__ = ["beats", "playView", "trickWinner"]


def _vector(cards, trump) -> list[int]:
    return sorted((trump.power(card) for card in cards), reverse=True)


def _vectorBeats(candidate, best) -> bool:
    """降序牌力向量比较：先比公共前缀，前缀全同则张数多者胜。"""
    for left, right in zip(candidate, best):
        if left != right:
            return left > right
    return len(candidate) > len(best)


def _canCompare(candidate, lead, trump) -> bool:
    """能不能与领出牌同场竞技（同组，或全主牌毙副牌）。"""
    leadTrump = bool(lead["pattern"].is_trump)
    candTrump = bool(candidate["pattern"].is_trump)
    if candTrump:
        return True
    if leadTrump:
        return False
    return candidate["pattern"].group == lead["pattern"].group


def beats(candidate: dict, best: dict, lead: dict, trump) -> bool:
    """`candidate` 是否压过当前最大的一手（`lead` 是本轮领出）。"""
    leadPattern = lead["pattern"]
    candPattern = candidate["pattern"]

    if not _canCompare(candidate, lead, trump):
        return False
    # 结构不足（对子数少于领出）视为最小，不能赢（07 §1.6「无对才可跟单（视为最小）」）
    if candPattern.pairs < leadPattern.pairs:
        return False
    if candPattern.count < leadPattern.count:
        return False

    bestPattern = best["pattern"]
    if not _canCompare(best, lead, trump):
        # 当前最大那手其实是垫牌，候选只要合法就赢
        return True
    if bestPattern.is_trump and not candPattern.is_trump:
        return False
    if candPattern.is_trump and not bestPattern.is_trump:
        return True
    if bestPattern.pairs > candPattern.pairs and bestPattern.count == candPattern.count:
        # 对子数更多的一手结构更强（例如 2 对 vs 2 单）
        return False
    if candPattern.pairs > bestPattern.pairs and bestPattern.count == candPattern.count:
        # 反向同理：「无对才可跟单（视为最小）」，真对子压过凑数的两张单牌
        return True
    return _vectorBeats(_vector(candidate["cards"], trump), _vector(best["cards"], trump))


def trickWinner(lead: dict, plays, trump) -> int:
    """返回赢家在 `plays` 里的下标；同型同点时先出者（下标小者）保持为赢家。"""
    best = 0
    for index in range(1, len(plays)):
        if beats(plays[index], plays[best], lead, trump):
            best = index
    return best


def playView(cards, trump) -> dict:
    """事件/日志用的牌型摘要（04 §9.5 `event.played.pattern`）。"""
    pattern = patternOf(cards, trump)
    return {
        "kind": pattern.kind,
        "count": pattern.count,
        "pairs": pattern.pairs,
        "key_rank": pattern.top,
        "is_bomb": False,
    }
