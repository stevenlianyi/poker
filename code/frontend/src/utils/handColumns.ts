/**
 * 手牌竖列模型（05 §4.5.4，改正 #12、#13、#16）。
 *
 * 这里只做**展示分组**：先按当前排序档排序，再把排序后相邻且点数相同的牌
 * 收进同一竖列；整理态只额外把掼蛋的整条顺子压进同一竖列（拖拉机/连对不竖排）。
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

export type HandColumnKind = 'normal' | 'straight'

export interface HandColumn {
  /** 列的唯一键（含排序分段与首张牌，用于展开状态） */
  key: string
  /** 列内全部牌实例 ID：普通列按花色 → 副号，顺子列按当前排序档 */
  ids: string[]
  /** `straight` 仅用于整理态的整条顺子列；普通同点数竖列为 `normal` */
  kind: HandColumnKind
}

/** 同一竖列最多渲染的牌面数（05 §4.5.4） */
export const HAND_COLUMN_VISIBLE_LIMIT = 5

/** 顺子恰好 5 张（竞技掼蛋规则：五个牌点相邻的单张，不多不少） */
export const HAND_STRAIGHT_LENGTH = 5
/** 兼容旧引用 */
export const HAND_STRAIGHT_MIN_LENGTH = HAND_STRAIGHT_LENGTH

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
  view?: TrumpView | null
): string[] {
  return [...cards].sort((left, right) => {
    const leftKey = splitCardKey(left).key
    const rightKey = splitCardKey(right).key
    const diff = compareHandKeys(leftKey, rightKey, mode, view)
    if (diff !== 0) return diff
    return splitCardKey(left).deckIndex - splitCardKey(right).deckIndex
  })
}

export function buildHandColumns(
  cards: string[],
  mode: HandSortMode,
  view?: TrumpView | null
): HandColumn[] {
  const sorted = sortHandCards(cards, mode, view)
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

/** 牌实例 ID → 顺子序列取值：2..10、J11、Q12、K13、A14；王/牌背不参与 */
function straightSequenceValue(cardId: string): number | null {
  const info = cardInfo(splitCardKey(cardId).key)
  if (info.isJoker || info.isBack) return null
  if (info.face === 'A') return 14
  if (info.face === '2') return 2
  return info.rank > 0 ? info.rank : null
}

/**
 * 整理态列模型（改正 #16，05 v0.5 §4.5.4）：
 *
 * - 只把**顺子**（掼蛋：≥5 个相邻点数各取一张）压进同一竖列，列内按当前排序档排列；
 * - **拖拉机/连对不竖排**：同点数仍按普通竖列分组（例如 88 99 1010 仍是三列）；
 * - 同一段顺子只取一条（每个点数一张），剩余副本仍留在同点数竖列；
 * - A 优先作最大（10JQKA…），剩余 A 且 2–5 仍在时才补 A 作最小的顺子；
 * - 不做任何出牌/合法性判断；`allowStraights=false`（非掼蛋族）时等同普通竖列；
 * - 列顺序仍按当前排序档：以每列在完整排序结果中最靠前的牌定位。
 * - 未来扩展其他整理方式时，在此追加分组策略即可（目前只有顺子一种）。
 */
export function buildOrganizedHandColumns(
  cards: string[],
  mode: HandSortMode,
  view?: TrumpView | null,
  allowStraights = true
): HandColumn[] {
  if (!allowStraights) return buildHandColumns(cards, mode, view)
  const sorted = sortHandCards(cards, mode, view)
  const order = new Map(sorted.map((id, index) => [id, index] as const))
  const byValue = new Map<number, string[]>()
  for (const id of sorted) {
    const value = straightSequenceValue(id)
    if (value === null) continue
    const bucket = byValue.get(value)
    if (bucket) bucket.push(id)
    else byValue.set(value, [id])
  }

  const straightGroups: Array<{ values: number[]; ids: string[] }> = []
  const take = (values: number[]): string[] => {
    const ids: string[] = []
    for (const value of values) {
      // 序列取值 1 与 14 都是 A，共用同一组（2..14 的 A 已使用时不重复取）
      const bucket = byValue.get(value === 1 ? 14 : value)
      const id = bucket?.shift()
      if (id) ids.push(id)
    }
    return ids
  }

  // 普通点数段 2..14（A 作最大）：每个点数取一张，恰好 5 张成一条竖列；
  // 连续段超过 5 张时取最低的 5 张，余下点回普通列（竞技规则顺子固定 5 张）。
  let value = 2
  while (value <= 14) {
    if (!byValue.get(value)?.length) {
      value += 1
      continue
    }
    let end = value
    while (end + 1 <= 14 && byValue.get(end + 1)?.length) end += 1
    if (end - value + 1 >= HAND_STRAIGHT_LENGTH) {
      const values = Array.from({ length: HAND_STRAIGHT_LENGTH }, (_, index) => value + index)
      straightGroups.push({ values, ids: take(values) })
      value += HAND_STRAIGHT_LENGTH
    } else {
      value = end + 1
    }
  }

  // A 作最小（A2345）：只用剩余牌，避免同一张 A 同时当 1 和 14
  if (byValue.get(14)?.length && [2, 3, 4, 5].every((item) => byValue.get(item)?.length)) {
    straightGroups.push({ values: [1, 2, 3, 4, 5], ids: take([1, 2, 3, 4, 5]) })
  }

  if (!straightGroups.length) return buildHandColumns(cards, mode, view)

  const straightIds = new Set<string>()
  const straightColumns: HandColumn[] = straightGroups.map((group) => {
    const ids = [...group.ids].sort(
      (left, right) => (order.get(left) ?? 0) - (order.get(right) ?? 0)
    )
    ids.forEach((id) => straightIds.add(id))
    const first = group.values[0]
    const last = group.values[group.values.length - 1]
    return {
      key: `O|${first}-${last}|${ids[0]}`,
      ids,
      kind: 'straight'
    }
  })

  const normalColumns = buildHandColumns(
    cards.filter((id) => !straightIds.has(id)),
    mode,
    view
  )
  const anchored = [...straightColumns, ...normalColumns].map((column) => ({
    column,
    anchor: Math.min(...column.ids.map((id) => order.get(id) ?? 0))
  }))
  anchored.sort((left, right) => left.anchor - right.anchor)
  return anchored.map((item) => item.column)
}

/**
 * 整理态顺子列的可切换组合：从服务端 `legal` 里挑出与列同点数构成、且恰好
 * 5 张的组合。只按点数签名匹配（前端不推断牌型合法性），每个组合都是可直接
 * 提交的具体牌实例；同点数不同花色的重复牌因此各成一条可切换组合。
 */
export function straightVariantsFor(ids: string[], legalCardSets: string[][]): string[][] {
  const signature = (list: string[]): string =>
    list
      .map((id) => cardInfo(splitCardKey(id).key).rank)
      .sort((left, right) => left - right)
      .join(',')
  const want = signature(ids)
  const seen = new Set<string>()
  const result: string[][] = []
  for (const set of legalCardSets) {
    if (set.length !== ids.length || signature(set) !== want) continue
    const key = [...set].sort().join(',')
    if (seen.has(key)) continue
    seen.add(key)
    result.push([...set])
  }
  return result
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
