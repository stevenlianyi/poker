"""拱猪 出牌、跟牌、垫牌校验（07 §2.6、§2.10）。

四条硬规则：

1. **有牌必跟**：领出花色 F，手里有 F 必须跟 F；缺门才可垫牌（任意牌，恒为最小）。
2. **领对子必跟对**：两副牌领对子时，手里有 F 的对子必须出对子；无对子则出 F 的任意
   两张；只剩 1 张 F 时必须带上这一张；缺门则垫 2 张。
3. **明亮牌限制**：该花色**第一次出牌**时，明亮牌不得领出、不得跟出；手里该花色只剩
   这一张（一对）时例外（07 §2.5「出牌限制」、§2.10）。
4. **首局首引**：持 ♣2 者先出且首引必须是 ♣2（07 §2.4）。

明亮牌限制只作用于「该花色首次出牌」这一个时机，因此实现上以**本轮领出花色**为锚：
跨花色垫牌（别人领 ♥、我垫明亮 ♠Q）不受限（07 §2.5「缺门垫牌」）；暗亮完全不受限。

**限制让位**：07 的例外条款只写了「只剩这一张」。但当手里该花色全是明亮牌（例如两副牌
的两张明亮 ♠Q，而 ♠ 首次被领单张）时，死守限制会让玩家**无牌可出**——牌局无法继续。
因此这里补一条工程化兜底：若「所有结构合法的出牌」都撞明亮限制，则限制让位（不再拒绝）。
这不改变任何一条有替代方案时的判定（07 §5.4 的 9e/9f/9h 全部维持原判）。
"""

from __future__ import annotations

from game.base import EngineError
from game.cards import RANK_TWO, SUIT_CLUB, cardText, cardsText, suitName
from game.families.gongzhu.compare import isPair
from game.families.gongzhu.reveal import REVEAL_BRIGHT, stateOf

__all__ = [
    "LEGAL_LIMIT",
    "enumerateFollows",
    "enumerateLeads",
    "isBrightBlocked",
    "validatePlay",
]

# `legal_actions` 枚举上限：两副牌缺门垫牌的组合数是 C(26,2)=325，按协议只给前 N 条，
# 服务端校验才是权威（04 §9.6「legal.actions 恒为服务端判定结果」）。
LEGAL_LIMIT = 200


def _suitCards(hand, suit: str) -> list:
    return [card for card in hand if card.suit == suit]


def _hasPair(cards) -> bool:
    seen: dict[tuple[str, int], int] = {}
    for card in cards:
        key = (card.suit, int(card.rank))
        seen[key] = seen.get(key, 0) + 1
        if seen[key] >= 2:
            return True
    return False


def isBrightBlocked(hand, cards, suit: str, states: dict, suitOpened) -> bool:
    """明亮牌在「该花色首次出牌」时是否被限制（07 §2.5）。

    `suitOpened` 是**已完成轮次**里出现过的花色集合：当前轮若领出花色尚未出现过，
    就是该花色的首次出牌。例外：手里该花色只剩本次要出的这些牌时放行
    （一副牌是「只剩这一张」，两副牌是「只剩这一对」）。
    """
    if suit in (suitOpened or set()):
        return False
    brightPlayed = [
        card for card in cards if card.suit == suit and stateOf(states, card.id) == REVEAL_BRIGHT
    ]
    if not brightPlayed:
        return False
    suitCount = len(_suitCards(hand, suit))
    playedCount = len([card for card in cards if card.suit == suit])
    return suitCount > playedCount


def _brightYields(hand, options, states, suitOpened) -> bool:
    """所有结构合法的出牌都撞明亮限制时返回 True（限制让位，否则玩家无牌可出）。"""
    if not options:
        return False
    for option in options:
        cards = option["cards"]
        suit = str(option.get("suit") or cards[0].suit)
        if not isBrightBlocked(hand, cards, suit, states, suitOpened):
            return False
    return True


# ---------------------------------------------------------------- 校验


def _validateLead(hand, cards, decks: int, states: dict, suitOpened, mustLeadClub2: bool) -> None:
    if len(cards) == 1:
        pass
    elif len(cards) == 2:
        if int(decks) < 2:
            raise EngineError("ILLEGAL_PLAY", "一副牌只能一张一张出")
        if not isPair(cards):
            raise EngineError("ILLEGAL_PLAY", "领出两张必须是对子（同花色同点数）")
    else:
        raise EngineError("WRONG_CARD_COUNT", "一次只能出 1 张或 2 张")

    if mustLeadClub2:
        only = cards[0]
        if len(cards) != 1 or only.suit != SUIT_CLUB or int(only.rank) != RANK_TWO:
            raise EngineError("ILLEGAL_PLAY", "首局首引必须是 ♣2")

    suit = cards[0].suit
    if isBrightBlocked(hand, cards, suit, states, suitOpened):
        options = _leadOptions(hand, decks, states, suitOpened)
        if not _brightYields(hand, options, states, suitOpened):
            raise EngineError(
                "ILLEGAL_PLAY",
                f"{suitName(suit) or suit} 首次出牌，明亮牌不能领出（手里该花色只剩这一张/对时例外）",
            )


def _validateFollow(hand, cards, lead: dict, states: dict, suitOpened) -> None:
    leadSuit = str(lead.get("suit") or "")
    leadCards = list(lead.get("cards") or ())
    expected = len(leadCards)
    if len(cards) != expected:
        raise EngineError("WRONG_CARD_COUNT", f"本轮每人出 {expected} 张")

    suitCards = _suitCards(hand, leadSuit)
    suitLabel = suitName(leadSuit) or leadSuit
    if expected == 1:
        if suitCards and cards[0].suit != leadSuit:
            raise EngineError("ILLEGAL_PLAY", f"手里有 {suitLabel}，必须跟 {suitLabel}")
    else:
        if len(suitCards) >= 2:
            if _hasPair(suitCards):
                if not (isPair(cards) and cards[0].suit == leadSuit):
                    raise EngineError("ILLEGAL_PLAY", f"手里有 {suitLabel} 对子，必须跟对子")
            elif any(card.suit != leadSuit for card in cards):
                raise EngineError("ILLEGAL_PLAY", f"手里有 {suitLabel}，必须跟 {suitLabel}")
        elif len(suitCards) == 1:
            if suitCards[0].id not in {card.id for card in cards}:
                raise EngineError("ILLEGAL_PLAY", f"手里唯一一张 {suitLabel} 必须跟出")

    if isBrightBlocked(hand, cards, leadSuit, states, suitOpened):
        options = _followOptions(hand, lead, states, suitOpened)
        if not _brightYields(hand, options, states, suitOpened):
            raise EngineError(
                "ILLEGAL_PLAY",
                f"{suitLabel} 首次出牌，明亮牌不能跟出（手里该花色只剩这一张/对时例外）",
            )


def validatePlay(hand, cards, lead, decks: int, states: dict, suitOpened,
                 mustLeadClub2: bool = False) -> None:
    """校验一次出牌；不合法抛 `EngineError`（04 §10.2）。

    `lead=None` 表示领出；否则 `lead={"suit","cards","isPair"}` 是当前轮的领出牌。
    """
    if not cards:
        raise EngineError("WRONG_CARD_COUNT", "没有选择要出的牌")
    if len(cards) > 2:
        raise EngineError("WRONG_CARD_COUNT", "一次只能出 1 张或 2 张")
    handIDs = {card.id for card in hand}
    for card in cards:
        if card.id not in handIDs:
            raise EngineError("NOT_IN_HAND", f"{cardText(card.id)} 不在你的手牌中")
    if len({card.id for card in cards}) != len(cards):
        raise EngineError("ILLEGAL_PLAY", "同一张牌不能出两次")

    if lead is None:
        _validateLead(hand, cards, decks, states, suitOpened, mustLeadClub2)
    else:
        _validateFollow(hand, cards, lead, states, suitOpened)


# ---------------------------------------------------------------- 合法动作枚举


def _leadOptions(hand, decks: int, states: dict, suitOpened) -> list[dict]:
    """结构合法的领出候选（不含首引 ♣2 限制、不含明亮过滤）。"""
    options: list[dict] = []
    for card in hand:
        options.append({"cards": [card], "kind": "single", "suit": card.suit})
    if int(decks) >= 2:
        groups: dict[tuple[str, int], list] = {}
        for card in hand:
            groups.setdefault((card.suit, int(card.rank)), []).append(card)
        for (suit, _rank), group in groups.items():
            if len(group) >= 2:
                options.append({"cards": group[:2], "kind": "pair", "suit": suit})
    return options


def enumerateLeads(hand, decks: int, states: dict, suitOpened, mustLeadClub2: bool = False,
                   limit: int = LEGAL_LIMIT) -> list[dict]:
    """领出候选：单张（受明亮限制）+ 两副牌的对子。"""
    if mustLeadClub2:
        return [
            {"cards": [card], "kind": "single", "label": f"首引 {cardText(card.key)}"}
            for card in hand
            if card.suit == SUIT_CLUB and int(card.rank) == RANK_TWO
        ][:limit]

    structural = _leadOptions(hand, decks, states, suitOpened)
    kept = [
        option
        for option in structural
        if not isBrightBlocked(hand, option["cards"], option["suit"], states, suitOpened)
    ]
    options = kept or structural
    result = []
    for option in options:
        cards_ = option["cards"]
        label = (
            f"出 {cardText(cards_[0].key)}"
            if option["kind"] == "single"
            else f"出一对 {cardText(cards_[0].key)}"
        )
        result.append({"cards": cards_, "kind": option["kind"], "label": label})
    return result[:limit]


def _followOptions(hand, lead: dict, states: dict, suitOpened) -> list[dict]:
    """结构合法的跟牌候选（按有牌必跟 / 领对子必跟对裁剪，不含明亮过滤）。"""
    leadSuit = str(lead.get("suit") or "")
    expected = len(lead.get("cards") or ())
    suitCards = _suitCards(hand, leadSuit)
    options: list[dict] = []

    if expected == 1:
        pool = suitCards if suitCards else list(hand)
        for card in pool:
            options.append({"cards": [card], "kind": "follow", "suit": leadSuit})
        return options

    if len(suitCards) >= 2:
        groups: dict[tuple[str, int], list] = {}
        for card in suitCards:
            groups.setdefault((card.suit, int(card.rank)), []).append(card)
        pairs = [group[:2] for group in groups.values() if len(group) >= 2]
        if pairs:
            return [{"cards": pair, "kind": "follow", "suit": leadSuit} for pair in pairs]
        pool = suitCards
    elif len(suitCards) == 1:
        return [
            {"cards": [suitCards[0], card], "kind": "follow", "suit": leadSuit}
            for card in hand
            if card.suit != leadSuit
        ]
    else:
        pool = list(hand)

    for first in range(len(pool)):
        for second in range(first + 1, len(pool)):
            options.append({"cards": [pool[first], pool[second]], "kind": "follow", "suit": leadSuit})
    return options


def enumerateFollows(hand, lead: dict, decks: int, states: dict, suitOpened,
                     limit: int = LEGAL_LIMIT) -> list[dict]:
    """跟牌候选：按「有牌必跟 / 领对子必跟对 / 缺门可垫」裁剪，并过滤明亮限制。"""
    leadSuit = str(lead.get("suit") or "")
    structural = _followOptions(hand, lead, states, suitOpened)
    kept = [
        option
        for option in structural
        if not isBrightBlocked(hand, option["cards"], leadSuit, states, suitOpened)
    ]
    options = kept or structural
    result = []
    for option in options:
        cards_ = option["cards"]
        follows = all(card.suit == leadSuit for card in cards_)
        kind = "follow" if follows else "discard"
        keys = cardsText(cards_)
        result.append(
            {
                "cards": cards_,
                "kind": kind,
                "label": f"跟 {keys}" if follows else f"垫 {keys}",
            }
        )
    return result[:limit]
