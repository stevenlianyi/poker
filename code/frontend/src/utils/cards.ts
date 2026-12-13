/**
 * 牌面工具（05 §5.1、§5.2）。
 *
 * 这里只有「牌实例 ID → 显示信息」的映射，**不维护 56 个键的清单**：
 * 资源是否存在由图片加载结果决定，缺图走 CSS 牌面回退，不在前端判规则。
 */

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

/** 同一花色内按 `♠♥♣♦` 排序用的序号（05 §4.5.4） */
export function suitOrderOf(cardKey: string): number {
  const index = SUIT_ORDER.indexOf(cardInfo(cardKey).suit)
  return index < 0 ? SUIT_ORDER.length : index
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
