/**
 * 牌面工具（05 §5.1、§5.2）。
 *
 * 这里只有「牌实例 ID → 显示信息」的映射，**不维护 56 个键的清单**：
 * 资源是否存在由图片加载结果决定，缺图走 CSS 牌面回退，不在前端判规则。
 */

import type { TrumpView } from '../types'

/** 05 §5.5：整皮肤不可用时的兜底皮肤 */
export const FALLBACK_SKIN_CODE = 'cc0-classic'

const SUIT_NAMES: Record<string, string> = { S: '黑桃', H: '红桃', C: '梅花', D: '方片' }
const SUIT_GLYPHS: Record<string, string> = { S: '♠', H: '♥', C: '♣', D: '♦' }
const SUIT_ORDER = ['S', 'H', 'C', 'D']

/** 面值 → 07 §0.1 的 rank（2 落在 A 之上，王为 16/17） */
const RANK_BY_FACE: Record<string, number> = {
  '2': 15,
  '3': 3,
  '4': 4,
  '5': 5,
  '6': 6,
  '7': 7,
  '8': 8,
  '9': 9,
  '10': 10,
  J: 11,
  Q: 12,
  K: 13,
  A: 14
}

export const JOKER_KEYS = { small: 'JOKER_SMALL', big: 'JOKER_BIG' } as const

/** 05 §5.1 的牌面字面值顺序：2…10、J、Q、K、A（A 在 K 之后） */
const CARD_RANK_FACES = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A'] as const

/**
 * 56 个 card_key，按 05 §5.1 分组。
 *
 * 只用于管理页的「56 槽位」展示与清单缺键时的兜底；
 * 牌桌渲染仍以服务端下发的牌实例为准，不在前端判规则。
 */
export const CARD_KEY_GROUPS: Array<{ name: string; keys: string[] }> = [
  ...SUIT_ORDER.map((suit) => ({
    name: SUIT_NAMES[suit],
    keys: CARD_RANK_FACES.map((face) => `${suit}${face}`)
  })),
  { name: '王与牌背', keys: [JOKER_KEYS.small, JOKER_KEYS.big, 'BACK_BLUE', 'BACK_RED'] }
]

export interface CardKeyParts {
  /** 不带 `#deck_index` 的资源键，如 `S7`、`JOKER_BIG` */
  key: string
  /** 牌实例 ID 里 `#` 之后的副号，从 0 起（04 §1） */
  deckIndex: number
}

export interface CardFaceInfo {
  key: string
  /** 花色（S/H/C/D），王与牌背为空串 */
  suit: string
  /** 牌面字面值：2…10、J、Q、K、A；王为空串 */
  face: string
  rank: number
  /** 无障碍文案：黑桃A / 红桃5 / 小王 / 大王 / 牌背 */
  alt: string
  /** CSS 回退用：点数文本（王为「小王」「大王」） */
  fallbackText: string
  /** CSS 回退用：花色字形（王为空） */
  glyph: string
  /** 红桃/方片用 vermilion（05 §2.1） */
  red: boolean
  isJoker: boolean
  isBack: boolean
}

/** `S7#0` → `{ key: 'S7', deckIndex: 0 }`；不带序号时按 0 处理 */
export function splitCardKey(cardKey: string): CardKeyParts {
  const raw = String(cardKey || '').trim().toUpperCase()
  const [key, index] = raw.split('#')
  const deckIndex = Number.parseInt(index ?? '0', 10)
  return { key, deckIndex: Number.isFinite(deckIndex) ? deckIndex : 0 }
}

/** 牌实例 ID → 显示信息；未知键不抛错，按「未知牌」渲染（服务端下发什么就显示什么） */
export function cardInfo(cardKey: string): CardFaceInfo {
  const { key } = splitCardKey(cardKey)

  if (key === JOKER_KEYS.small || key === JOKER_KEYS.big) {
    const big = key === JOKER_KEYS.big
    return {
      key,
      suit: '',
      face: '',
      rank: big ? 17 : 16,
      alt: big ? '大王' : '小王',
      fallbackText: big ? '大王' : '小王',
      glyph: '',
      red: big,
      isJoker: true,
      isBack: false
    }
  }

  if (key === 'BACK_BLUE' || key === 'BACK_RED') {
    return {
      key,
      suit: '',
      face: '',
      rank: 0,
      alt: '牌背',
      fallbackText: '',
      glyph: '',
      red: key === 'BACK_RED',
      isJoker: false,
      isBack: true
    }
  }

  const suit = key.slice(0, 1)
  const face = key.slice(1)
  const suitName = SUIT_NAMES[suit] ?? ''
  const rank = RANK_BY_FACE[face] ?? 0

  return {
    key,
    suit: SUIT_NAMES[suit] ? suit : '',
    face,
    rank,
    alt: suitName ? `${suitName}${face}` : key,
    fallbackText: face || key,
    glyph: SUIT_GLYPHS[suit] ?? '',
    red: suit === 'H' || suit === 'D',
    isJoker: false,
    isBack: false
  }
}

/** 07 §0.1 的 rank：2→15、3–10 原值、J11–A14、小王 16、大王 17 */
export function rankOf(cardKey: string): number {
  return cardInfo(cardKey).rank
}

/** 级别号（2..14）→ 牌堆 rank（2 用 15 表示）；与后端 `levelRank()` 同口径 */
export function levelRankOf(level: number | null | undefined): number {
  const value = Number(level || 0)
  if (!Number.isFinite(value) || value <= 0) return 0
  return value === 2 ? 15 : value
}

/** 自然点数：A14…3，2（牌堆 rank 15）按小牌 2 处理；王保留 16/17 */
function naturalPowerOf(info: CardFaceInfo): number {
  if (info.isJoker) return info.rank
  return info.rank === 15 ? 2 : info.rank
}

/** 掼蛋牌点序（07 §3.2）：大王 > 小王 > 级牌 > A > K > … > 3 > 2 */
export function guandanPowerOf(cardKey: string, levelRank: number): number {
  const info = cardInfo(cardKey)
  if (info.isJoker) return info.rank
  if (levelRank > 0 && info.rank === levelRank) return 15
  return naturalPowerOf(info)
}

/**
 * 升级(双扣)牌点序（07 §1.2）：大王 > 小王 > 主级牌 > 副级牌 > 主花色 A..2 > 副牌 A..2；
 * 无主局：大王 > 小王 > 四色级牌同档 > A..2（2 最小）。
 */
export function shuangkouPowerOf(cardKey: string, view: TrumpView): number {
  const info = cardInfo(cardKey)
  if (info.isJoker) return info.rank === 17 ? 5000 : 4000
  const levelRank = levelRankOf(view.level)
  if (levelRank > 0 && info.rank === levelRank) {
    const mainLevel = !view.no_trump && info.suit === String(view.suit || '')
    return mainLevel ? 3200 : 3100
  }
  const natural = naturalPowerOf(info)
  if (view.no_trump) return 1000 + natural
  return (info.suit === String(view.suit || '') ? 2000 : 1000) + natural
}

/**
 * 手牌排序用的牌力（只改展示、不用于判规则）：
 * - 升级(双扣)传 `trump`：按主牌/副牌与级牌序；
 * - 掼蛋传级牌牌堆 rank（`wild.rank`，打 2 为 15）：级牌 > A > … > 2；
 * - 拱猪/无上下文：A > K > … > 3 > 2（牌堆 rank 15 的 2 在显示排序里仍是小牌）。
 */
export function handPowerOf(
  cardKey: string,
  view?: TrumpView | null,
  levelRank?: number | null
): number {
  if (view) return shuangkouPowerOf(cardKey, view)
  const level = Number(levelRank || 0)
  if (level > 0) return guandanPowerOf(cardKey, level)
  return naturalPowerOf(cardInfo(cardKey))
}

/** 掼蛋本局已出完名次（1..4）→ 徽标文案；0 / 无效返回空串 */
export function finishedRankLabel(rank: number | null | undefined): string {
  switch (Number(rank || 0)) {
    case 1:
      return '上游'
    case 2:
      return '二游'
    case 3:
      return '三游'
    case 4:
      return '下游'
    default:
      return ''
  }
}

/** 同一花色内按 `♠♥♣♦` 排序用的序号（05 §4.5.4） */
export function suitOrderOf(cardKey: string): number {
  const index = SUIT_ORDER.indexOf(cardInfo(cardKey).suit)
  return index < 0 ? SUIT_ORDER.length : index
}

/**
 * 升级(双扣) 主牌判定（07 §1.2，与后端 `trump.TrumpContext.isTrump()` 同口径）。
 *
 * 王恒为主；有主局 = 主花色 + 级牌；无主局 = 王 + 级牌（四色级牌同为主牌，
 * 不再有「无主局级牌不算主」的变体）。金框与「主牌」排序共用这一处判断，
 * 不在组件里另写一套。
 */
export function isTrumpKey(cardKey: string, view: TrumpView | null | undefined): boolean {
  if (!view) return false
  const info = cardInfo(cardKey)
  if (info.isJoker) return true
  const level = Number(view.level || 0)
  if (level > 0 && info.rank === (level === 2 ? 15 : level)) {
    return true
  }
  if (view.no_trump) return false
  return info.suit === String(view.suit || '')
}

/**
 * 主牌区内的显示档位（05 §4.5.4「主牌归拢、主花色靠左」）：
 * `0` 主花色、`1` 级牌（非主花色）、`2` 王；非主牌返回 `-1`。
 */
export function trumpTierOf(cardKey: string, view: TrumpView | null | undefined): number {
  if (!isTrumpKey(cardKey, view) || !view) return -1
  const info = cardInfo(cardKey)
  if (info.isJoker) return 2
  if (!view.no_trump && info.suit === String(view.suit || '')) return 0
  return 1
}

/** 手牌排序档（05 §4.5.4）：点数降序 / 花色升序 / 主牌归拢 */
export type HandSortMode = 'rank' | 'suit' | 'trump'

/**
 * 两个牌键的手牌显示先后（`<0` 表示 `left` 在前）；只改展示，不改牌 ID。
 *
 * - `rank`：点数降序，同点按 `♠♥♣♦`；
 * - `suit`：花色 `♠♥♣♦` 升序，同花色点数降序；
 * - `trump`：主牌整体在前，组内主花色 → 级牌 → 王，各自点数降序，
 *   同档同点数再按 ♠♥♣♦（副花色级牌因此按花色分列）；
 *   非主牌沿用「花色 → 点数降序」。无 `trump` 段时等价于 `rank`。
 *
 * 「点数降序」一律按本族牌点大小（`handPowerOf`），不是牌堆 rank：
 * 升级(双扣)看主/副与级牌，掼蛋看级牌（级牌 > A > … > 2，2 最小），拱猪 A..2。
 */
export function compareHandKeys(
  left: string,
  right: string,
  mode: HandSortMode,
  view?: TrumpView | null,
  levelRank?: number | null
): number {
  if (mode === 'trump' && view) {
    const leftTrump = isTrumpKey(left, view)
    const rightTrump = isTrumpKey(right, view)
    if (leftTrump !== rightTrump) return leftTrump ? -1 : 1
    if (leftTrump) {
      const tierDiff = trumpTierOf(left, view) - trumpTierOf(right, view)
      if (tierDiff !== 0) return tierDiff
      const powerDiff = handPowerOf(right, view) - handPowerOf(left, view)
      if (powerDiff !== 0) return powerDiff
      const suitDiff = suitOrderOf(left) - suitOrderOf(right)
      return suitDiff !== 0 ? suitDiff : left.localeCompare(right)
    }
    const suitDiff = suitOrderOf(left) - suitOrderOf(right)
    if (suitDiff !== 0) return suitDiff
    const powerDiff = handPowerOf(right, view) - handPowerOf(left, view)
    return powerDiff !== 0 ? powerDiff : left.localeCompare(right)
  }
  if (mode === 'suit') {
    const suitDiff = suitOrderOf(left) - suitOrderOf(right)
    if (suitDiff !== 0) return suitDiff
    const powerDiff = handPowerOf(right, view, levelRank) - handPowerOf(left, view, levelRank)
    return powerDiff !== 0 ? powerDiff : left.localeCompare(right)
  }
  const powerDiff = handPowerOf(right, view, levelRank) - handPowerOf(left, view, levelRank)
  if (powerDiff !== 0) return powerDiff
  const suitDiff = suitOrderOf(left) - suitOrderOf(right)
  return suitDiff !== 0 ? suitDiff : left.localeCompare(right)
}

/** `{BASE_URL}cards/{skin}/{key}.svg`；部署在 `/pokerapp/` 时即 `/pokerapp/cards/cc0-classic/SA.svg` */
export function cardAssetUrl(cardKey: string, skinCode = FALLBACK_SKIN_CODE): string {
  const { key } = splitCardKey(cardKey)
  const skin = (skinCode || FALLBACK_SKIN_CODE).replace(/^\/+|\/+$/g, '')
  const base = import.meta.env.BASE_URL.replace(/\/+$/, '')
  return `${base}/cards/${skin}/${key}.svg`
}

/** 牌面宽高比 5:7（05 §5.2） */
export const CARD_ASPECT = 5 / 7
