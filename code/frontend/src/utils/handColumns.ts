/**
 * 手牌竖列模型（05 §4.5.4，改正 #12、#13、#21）。
 *
 * 这里只做**展示分组**：先按当前排序档排序，再把排序后相邻且点数相同的牌
 * 收进同一竖列；整理态额外把当前「整理牌」候选组合的牌收进一条组合列。
 * 不改牌实例 ID、不判断规则合法性。组件与测试共用。
 */
import type { TrumpView } from '../types'
import type { HandSortMode } from './cards'
import {
  cardInfo,
  compareHandKeys,
  isTrumpKey,
  splitCardKey,
  suitOrderOf,
  trumpTierOf
} from './cards'
import type { OrganizeComboKind } from './handCombos'

export type HandColumnKind = 'normal' | OrganizeComboKind

export interface HandColumn {
  /** 列的唯一键（含排序分段与首张牌，用于展开状态）；组合列为 `combo|候选键` */
  key: string
  /** 列内全部牌实例 ID：普通列按花色 → 副号，组合列按当前排序档 */
  ids: string[]
  /** `normal` 同点数竖列；其余为当前整理牌候选的组合列 */
  kind: HandColumnKind
}

/** 同一竖列最多渲染的牌面数（05 §4.5.4） */
export const HAND_COLUMN_VISIBLE_LIMIT = 5

/**
 * 排序分段的列键：
 * - `rank`：同点数一列（跨花色合并）；
 * - `suit`：同花色 + 同点数一列（不同花色不合并）；
 * - `trump`（升级/双扣）：主牌按档位 + 花色 + 点数分开，副牌按花色 + 点数分开
 *   （不同花色的同点数牌不竖排，例如 ♠2 与 ♣2、♠K 与 ♣K 各成一列）；
 * - 王各自成列。
 */
export function handColumnGroupKey(
  cardKey: string,
  mode: HandSortMode,
  view?: TrumpView | null
): string {
  const { key } = splitCardKey(cardKey)
  const info = cardInfo(key)
  if (info.isJoker) return `J|${info.key}`
  if (mode === 'suit') return `S|${info.suit}|${info.rank}`
  if (mode === 'trump' && view) {
    if (isTrumpKey(key, view)) return `T|${trumpTierOf(key, view)}|${info.suit}|${info.rank}`
    return `N|${info.suit}|${info.rank}`
  }
  return `R|${info.rank}`
}

/**
 * 按当前排序档生成竖列（05 §4.5.4）。
 *
 * 先把牌实例按 `compareHandKeys` 排序，再顺序扫描：只有**相邻**且列键相同的牌
 * 才进入同一列；列内按花色 `♠♥♣♦` → 副号升序排列。
 */
function sortHandCards(
  cards: string[],
  mode: HandSortMode,
  view?: TrumpView | null,
  levelRank?: number | null
): string[] {
  return [...cards].sort((left, right) => {
    const leftKey = splitCardKey(left).key
    const rightKey = splitCardKey(right).key
    const diff = compareHandKeys(leftKey, rightKey, mode, view, levelRank)
    if (diff !== 0) return diff
    return splitCardKey(left).deckIndex - splitCardKey(right).deckIndex
  })
}

export function buildHandColumns(
  cards: string[],
  mode: HandSortMode,
  view?: TrumpView | null,
  levelRank?: number | null
): HandColumn[] {
  const sorted = sortHandCards(cards, mode, view, levelRank)
  const buckets: Array<{ groupKey: string; ids: string[] }> = []
  for (const id of sorted) {
    const groupKey = handColumnGroupKey(splitCardKey(id).key, mode, view)
    const last = buckets[buckets.length - 1]
    if (last && last.groupKey === groupKey) last.ids.push(id)
    else buckets.push({ groupKey, ids: [id] })
  }

  return buckets.map((bucket) => {
    const ids = [...bucket.ids].sort((left, right) => {
      const suitDiff = suitOrderOf(left) - suitOrderOf(right)
      if (suitDiff !== 0) return suitDiff
      return splitCardKey(left).deckIndex - splitCardKey(right).deckIndex
    })
    return {
      key: `${bucket.groupKey}|${ids[0]}`,
      ids,
      kind: 'normal'
    }
  })
}

export interface ComboColumnSpec {
  /** 候选的结构键（HandCards 传入 OrganizeCandidate.key） */
  key: string
  kind: OrganizeComboKind
  /** 当前展示的牌实例（固定张数类型为当前变体；长度可变类型为最大组） */
  ids: string[]
}

/**
 * 把当前整理牌候选收进一条组合列，其余牌仍按当前排序档分普通竖列。
 * 列顺序按每列在完整排序结果中最靠前的牌定位；组合列本身固定为第一条候选列。
 */
export function buildComboColumns(
  cards: string[],
  mode: HandSortMode,
  view: TrumpView | null | undefined,
  combo: ComboColumnSpec,
  levelRank?: number | null
): HandColumn[] {
  const hand = new Set(cards)
  const comboIds = combo.ids.filter((id) => hand.has(id))
  if (!comboIds.length) return buildHandColumns(cards, mode, view, levelRank)
  const sorted = sortHandCards(cards, mode, view, levelRank)
  const order = new Map(sorted.map((id, index) => [id, index] as const))
  const comboSet = new Set(comboIds)
  const normalColumns = buildHandColumns(
    cards.filter((id) => !comboSet.has(id)),
    mode,
    view,
    levelRank
  )
  const comboColumn: HandColumn = {
    key: `combo|${combo.key}`,
    ids: [...comboIds].sort(
      (left, right) => (order.get(left) ?? 0) - (order.get(right) ?? 0)
    ),
    kind: combo.kind
  }
  const anchored = [comboColumn, ...normalColumns].map((column) => ({
    column,
    anchor: Math.min(...column.ids.map((id) => order.get(id) ?? 0))
  }))
  anchored.sort((left, right) => left.anchor - right.anchor)
  return anchored.map((item) => item.column)
}

/**
 * 一列最多显示 5 张牌面：超过上限时优先保留 `priority` 为真的牌
 * （带主/亮/配/分等状态角标的牌），其余按列内顺序补足，最后仍按列内顺序返回。
 */
export function pickVisibleColumnIds(
  ids: string[],
  limit: number,
  priority: (id: string) => boolean
): string[] {
  if (ids.length <= limit) return [...ids]
  const chosen = new Set<string>()
  for (const id of ids) {
    if (chosen.size >= limit) break
    if (priority(id)) chosen.add(id)
  }
  for (const id of ids) {
    if (chosen.size >= limit) break
    chosen.add(id)
  }
  return ids.filter((id) => chosen.has(id))
}
