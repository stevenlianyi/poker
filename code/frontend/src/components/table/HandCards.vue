<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import CardBadge from './CardBadge.vue'
import CardFace from '../CardFace.vue'
import type { HandSortMode } from '../../utils/cards'
import { cardInfo, splitCardKey, isTrumpKey } from '../../utils/cards'
import {
  HAND_COLUMN_VISIBLE_LIMIT,
  buildHandColumns,
  buildOrganizedHandColumns,
  pickVisibleColumnIds,
  straightVariantsFor
} from '../../utils/handColumns'
import type { HandColumn } from '../../utils/handColumns'
import type { TrumpView, WildView } from '../../types'

/**
 * 手牌（05 §4.5.4、§5.3）。
 *
 * - 默认点数降序 + 花色 `♠♥♣♦`；可切「按花色」；升级(双扣) 另有「主牌」档
 *   （主牌归拢在最左，组内主花色靠左；副牌仍按花色分组，不同花色同点数不竖排）；
 *   排序只改显示，不改牌 ID；
 * - 竖列叠放：排序后相邻且点数相同的牌收进同一竖列，列内按花色 → 副号排序；
 *   列内竖向叠放只露左上角牌名，列间可横向叠放，整手牌不横向滚动；
 * - 同一列最多渲染 5 张牌面：≤5 张全显；>5 张优先露出带角标的牌面并在列右下
 *   显示 `×N`（N＝列总张数），点击可展开整列逐张选；**任何情况下不丢总数**；
 * - 点击折叠态可见牌：整组本身是合法组合时切换同 `card_key` 全部副本；否则若
 *   服务端只给出单张动作（跟单牌拆对）则只切换一张；展开后仍逐张切换；
 * - 整理态（父组件按钮切换 `organized`）：把恰好 5 张的顺子压成一列（`straightOrganize`
 *   仅掼蛋为真），拖拉机/连对仍按同点数竖列；点顺子列整条选中，重复点同一列在
 *   服务端 legal 的各花色组合间循环切换；收起全部展开列、保留选中，不发动作；
 * - 升级(双扣)：主牌 / 级牌金框，无主局王与级牌金框（05 §4.5.2）；
 * - 掼蛋：级牌金框，红桃级牌（逢人配）额外 `badge-wild` 金虚线「配」，
 *   **永远显示原牌**，代哪张由服务端事件播报；
 * - 分牌角标只在拱猪手里出现（`scoreChips`），其他族不渲染；
 * - 选中 `translateY(-10px)` + `shadow-gold`；不可用牌 `opacity-45`；
 * - ←→ 在可见牌间移动焦点，Enter 提交、Space 选中/取消、Esc 取消并收起。
 */
type SortMode = HandSortMode

/** 列间默认间隙与最小步距（05 §4.5.4） */
const COLUMN_GAP = 6
const MIN_COLUMN_PITCH = 22

interface ColumnRow {
  columns: HandColumn[]
  /** 相邻列左缘步距（px）；不足时压缩到 22px，再不足折两行 */
  pitch: number
}

const props = withDefaults(
  defineProps<{
    cards: string[]
    sortMode?: SortMode
    selected?: string[]
    brightCards?: string[]
    dimCards?: string[]
    /** 服务端 `legal` 里出现过的牌实例 ID（只做集合比对） */
    playable?: string[]
    /** 服务端 `legal` 的出牌组合：折叠态据此决定整组选还是单张选（跟单牌可拆对） */
    legalCardSets?: string[][]
    interactive?: boolean
    dealing?: boolean
    dealToken?: number
    /** 升级(双扣)：主牌口径（服务端 `trump` 段），只用于金框显示 */
    trump?: TrumpView | null
    /** 掼蛋：逢人配口径（服务端 `wild` 段），只用于金框与「配」角标 */
    wild?: WildView | null
    /** 拱猪分牌角标开关（07 §2.3 只属于拱猪，其他族不渲染） */
    scoreChips?: boolean
    /** 手牌标题与排序 chip 是否自带一行；桌面骨架把排序 chip 放到自家小条右端 */
    showHeader?: boolean
    /** 固定牌宽（px）；不传则走默认断点宽度（手机端传 48，05 §7 不压缩） */
    cardWidth?: number
    /** 初始展开的列键（可选；用户点击 ×N 后由组件内部维护） */
    defaultExpanded?: string[]
    /** 整理态（05 §4.5.4）：由父组件按钮切换；只改变展示列，不发动作 */
    organized?: boolean
    /** 该族牌型含顺子（掼蛋）；为假时整理态只收起展开列并重排，不制造顺子列 */
    straightOrganize?: boolean
  }>(),
  {
    sortMode: 'rank',
    selected: () => [],
    brightCards: () => [],
    dimCards: () => [],
    playable: () => [],
    legalCardSets: () => [],
    interactive: true,
    dealing: false,
    dealToken: 0,
    trump: null,
    wild: null,
    scoreChips: false,
    showHeader: true,
    cardWidth: 0,
    defaultExpanded: () => [],
    organized: false,
    straightOrganize: false
  }
)

const emit = defineEmits<{
  (event: 'update:selected', value: string[]): void
  (event: 'update:sortMode', value: SortMode): void
  (event: 'submit'): void
}>()

const expanded = ref<string[]>([...props.defaultExpanded])
const container = ref<HTMLElement | null>(null)
const containerWidth = ref(0)
const viewportWidth = ref(typeof window !== 'undefined' ? window.innerWidth : 1440)

const playableSet = computed(() => new Set(props.playable))
const dimEnabled = computed(() => props.interactive && playableSet.value.size > 0)

/** 只有拿到服务端 `trump` 段（升级/双扣）才有「主牌」档与主牌金框 */
const canSortByTrump = computed(() => Boolean(props.trump))

/** 主牌 / 级牌金框（05 §4.5.2）：有主局看主花色与级牌，无主局看王与级牌 */
const goldKeys = computed(() => {
  const result = new Set<string>()
  // 掼蛋：级牌（四种花色）金框；逢人配再叠「配」角标
  const wildView = props.wild
  const wildLevel = wildView ? Number(wildView.rank || 0) : 0
  if (wildView && wildLevel > 0) {
    for (const id of props.cards) {
      const info = cardInfo(id)
      if (!info.isJoker && info.rank === wildLevel) result.add(info.key)
    }
    return result
  }
  const view = props.trump
  if (!view) return result
  for (const id of props.cards) {
    const key = splitCardKey(id).key
    if (isTrumpKey(key, view)) result.add(key)
  }
  return result
})

/** 逢人配牌键：红桃级牌，永远显示原牌（05 §4.5.2） */
const wildKeys = computed(() => {
  const view = props.wild
  const result = new Set<string>()
  if (!view) return result
  const level = Number(view.rank || 0)
  if (!level) return result
  for (const id of props.cards) {
    const info = cardInfo(id)
    if (!info.isJoker && info.suit === 'H' && info.rank === level) result.add(info.key)
  }
  return result
})

function isWild(key: string): boolean {
  return wildKeys.value.has(key)
}

function isGold(key: string): boolean {
  return goldKeys.value.has(key)
}

function cardKeyOf(id: string): string {
  return splitCardKey(id).key
}

/** 同一 `card_key` 的全部实例（折叠态点击切换整组副本；不丢 ID） */
const idsByKey = computed(() => {
  const map = new Map<string, string[]>()
  for (const id of props.cards) {
    const key = cardKeyOf(id)
    const bucket = map.get(key)
    if (bucket) bucket.push(id)
    else map.set(key, [id])
  }
  for (const ids of map.values()) {
    ids.sort((left, right) => splitCardKey(left).deckIndex - splitCardKey(right).deckIndex)
  }
  return map
})

/** 分数角标：文案按 07 §2.3，颜色之外还有正负号（05 §4.5.2） */
function scoreChip(cardKey: string): { text: string; sign: 'plus' | 'minus' | 'none' } | null {
  if (!props.scoreChips) return null
  const info = cardInfo(cardKey)
  if (info.isJoker || info.isBack) return null
  if (info.key === 'SQ') return { text: '−100', sign: 'minus' }
  if (info.key === 'DJ') return { text: '+100', sign: 'plus' }
  if (info.key === 'C10') return { text: '变', sign: 'none' }
  if (info.suit !== 'H') return null
  const table: Record<string, number> = {
    A: -50,
    K: -40,
    Q: -30,
    J: -20,
    '10': -10,
    '9': -10,
    '8': -10,
    '7': -10,
    '6': -10,
    '5': -10
  }
  const value = table[info.face]
  if (!value) return null
  return { text: `${value < 0 ? '−' : '+'}${Math.abs(value)}`, sign: value < 0 ? 'minus' : 'plus' }
}

function chipText(cardKey: string): string {
  return scoreChip(cardKey)?.text || ''
}

function chipSign(cardKey: string): 'plus' | 'minus' | 'none' {
  return scoreChip(cardKey)?.sign || 'none'
}

/** 带状态角标的牌面（主/亮/配/分）：列内超过 5 张时优先露出 */
const priorityIds = computed(() => {
  const result = new Set<string>()
  for (const id of props.cards) {
    const key = cardKeyOf(id)
    if (
      isGold(key) ||
      isWild(key) ||
      props.brightCards.includes(id) ||
      props.dimCards.includes(id) ||
      Boolean(scoreChip(key))
    ) {
      result.add(id)
    }
  }
  return result
})

/** 当前排序档下的竖列（05 §4.5.4） */
const columns = computed<HandColumn[]>(() =>
  buildOrganizedHandColumns(
    props.cards,
    props.sortMode,
    props.trump,
    props.organized && props.straightOrganize
  )
)

/** 整理态顺子列的可切换组合（服务端 legal 的具体牌实例；无 legal 时退化为列内代表牌） */
const straightVariants = computed<Map<string, string[][]>>(() => {
  const map = new Map<string, string[][]>()
  if (!props.organized || !props.straightOrganize) return map
  for (const column of columns.value) {
    if (column.kind !== 'straight') continue
    const variants = straightVariantsFor(column.ids, props.legalCardSets)
    map.set(column.key, variants.length ? variants : [column.ids])
  }
  return map
})

/** 每列当前停在第几条组合；点击顺子列时循环推进 */
const straightVariantIndex = ref<Record<string, number>>({})

function columnIds(column: HandColumn): string[] {
  if (column.kind !== 'straight') return column.ids
  const variants = straightVariants.value.get(column.key) || [column.ids]
  const index = straightVariantIndex.value[column.key]
  // 尚未点击时展示整理出的代表牌；点过之后展示与选中保持同一组合
  if (index === undefined) return column.ids
  return variants[index % variants.length] || column.ids
}

/** 顺子列当前展示的牌不重复出现在普通列（组合切换时同步排除） */
const displayedStraightIds = computed<Set<string>>(() => {
  const set = new Set<string>()
  if (!props.organized || !props.straightOrganize) return set
  for (const column of columns.value) {
    if (column.kind !== 'straight') continue
    for (const id of columnIds(column)) set.add(id)
  }
  return set
})

/** 渲染用列：顺子列展示当前组合，普通列剔除已被顺子列占用的牌 */
const resolvedColumns = computed<HandColumn[]>(() => {
  if (!props.organized || !props.straightOrganize) return columns.value
  return columns.value
    .map((column) => {
      if (column.kind === 'straight') return { ...column, ids: columnIds(column) }
      const ids = column.ids.filter((id) => !displayedStraightIds.value.has(id))
      return ids.length === column.ids.length ? column : { ...column, ids }
    })
    .filter((column) => column.ids.length > 0)
})

const columnOrder = computed(() => {
  const map = new Map<string, number>()
  columns.value.forEach((column, index) => map.set(column.key, index))
  return map
})

/** 固定牌宽：桌面 64px（lg+ 72px）、手机传 48px；叠放不压缩牌宽 */
const cardWidthPx = computed(() => {
  if (props.cardWidth > 0) return Math.max(44, props.cardWidth)
  const width = viewportWidth.value
  if (width >= 1024) return 72
  if (width >= 768) return 64
  if (width >= 640) return 56
  return 48
})

/** 列内竖向步距：桌面 20px（lg+ 22px）、手机 14px（U1/U5 实测回写） */
const stepPx = computed(() => {
  if (props.cardWidth > 0) return 14
  if (viewportWidth.value >= 1024) return 22
  if (viewportWidth.value >= 768) return 20
  return 14
})

const handStyle = computed(() => ({
  '--hand-card-w': `${cardWidthPx.value}px`,
  '--hand-step': `${stepPx.value}px`
}))

/**
 * 列间布局（05 §4.5.4）：优先单行，按可用宽度压缩列间步距到最小 22px；
 * 压到最小仍放不下时按列折两行，仍不横向滚动。
 */
const columnRows = computed<ColumnRow[]>(() => {
  const list = resolvedColumns.value
  if (!list.length) return []
  const width = cardWidthPx.value
  const available = containerWidth.value
  const desiredPitch = width + COLUMN_GAP

  const makeRow = (items: HandColumn[], allowBelowMin = false): ColumnRow => {
    if (items.length <= 1 || !available) return { columns: items, pitch: desiredPitch }
    const fit = (available - width) / (items.length - 1)
    const floor = allowBelowMin ? 8 : MIN_COLUMN_PITCH
    return { columns: items, pitch: Math.max(floor, Math.min(desiredPitch, fit)) }
  }

  if (!available || list.length === 1) return [makeRow(list)]
  if (width + (list.length - 1) * desiredPitch <= available + 0.5) return [makeRow(list)]

  const maxPerRow = Math.max(1, Math.floor((available - width) / MIN_COLUMN_PITCH + 1e-6) + 1)
  if (list.length <= maxPerRow) return [makeRow(list)]

  const firstCount = Math.min(maxPerRow, Math.ceil(list.length / 2))
  const secondCount = list.length - firstCount
  if (secondCount <= maxPerRow) {
    return [makeRow(list.slice(0, firstCount)), makeRow(list.slice(firstCount))]
  }
  // 极端多副牌：两行仍放不下最小步距，保持两行并继续压缩，不产生横向滚动
  const balanced = Math.ceil(list.length / 2)
  return [
    makeRow(list.slice(0, balanced), true),
    makeRow(list.slice(balanced), true)
  ]
})

function isExpanded(key: string): boolean {
  return expanded.value.includes(key)
}

function toggleExpand(key: string): void {
  expanded.value = isExpanded(key)
    ? expanded.value.filter((item) => item !== key)
    : [...expanded.value, key]
}

function columnExpanded(column: HandColumn): boolean {
  return column.ids.length > HAND_COLUMN_VISIBLE_LIMIT && isExpanded(column.key)
}

/** 列内该渲染的牌面：≤5 张全显；>5 张折叠 5 张（优先带角标），展开后全部 */
function visibleIds(column: HandColumn): string[] {
  if (columnExpanded(column)) return column.ids
  return pickVisibleColumnIds(column.ids, HAND_COLUMN_VISIBLE_LIMIT, (id) =>
    priorityIds.value.has(id)
  )
}

function columnStackStyle(count: number): Record<string, string> {
  return { '--hand-column-count': String(count) }
}

function cardStyle(index: number, columnIndex: number): Record<string, string | number> {
  return {
    '--hand-card-index': String(index),
    zIndex: columnIndex * 10 + index + 1
  }
}

function isSelected(id: string): boolean {
  return props.selected.includes(id)
}

function sameIdSet(left: string[], right: string[]): boolean {
  if (left.length !== right.length) return false
  const set = new Set(left)
  return right.every((id) => set.has(id))
}

/** 该 card_key 的整组本身是否就是一个合法出牌组合 */
function groupIsLegal(ids: string[]): boolean {
  return (props.legalCardSets || []).some((set) => sameIdSet(set, ids))
}

/** 整组不合法时，组内可作单张出的牌（跟单牌拆对用） */
function legalSinglesOf(ids: string[]): string[] {
  const sets = props.legalCardSets || []
  return ids.filter((id) => sets.some((set) => set.length === 1 && set[0] === id))
}

function keySelected(key: string): boolean {
  const ids = idsByKey.value.get(key) || []
  if (!ids.length) return false
  if (!groupIsLegal(ids) && ids.length > 1) {
    // 拆对模式：组内任一张合法单张被选中即视为选中（仅服务端给出单张动作时成立）
    return legalSinglesOf(ids).some((id) => isSelected(id))
  }
  return ids.every((id) => isSelected(id))
}

function emitSelection(ids: string[], add: boolean): void {
  const next = props.selected.filter((id) => !ids.includes(id))
  if (add) next.push(...ids)
  emit('update:selected', next)
}

/** 折叠态点击：整组合法则切换整组；整组不合法但单张可出时只切换那一张（跟单牌拆对） */
function toggleKey(key: string): void {
  if (!props.interactive) return
  const ids = idsByKey.value.get(key) || []
  if (!ids.length) return
  const singles = groupIsLegal(ids) ? [] : legalSinglesOf(ids)
  if (singles.length) {
    const id = singles[0]
    emitSelection([id], !isSelected(id))
    return
  }
  emitSelection(ids, !keySelected(key))
}

/** 展开态：只切换单个牌实例 ID */
function toggleCard(id: string): void {
  if (!props.interactive) return
  emitSelection([id], !isSelected(id))
}

function keyDimmed(key: string): boolean {
  if (!dimEnabled.value) return false
  const ids = idsByKey.value.get(key) || []
  return !ids.some((id) => playableSet.value.has(id))
}

function dimCard(id: string): boolean {
  return dimEnabled.value && !playableSet.value.has(id)
}

/** 顺子列按牌实例选中/高亮；普通列仍按 card_key 整组（拆对跟单除外） */
function cardSelected(column: HandColumn, id: string): boolean {
  if (columnExpanded(column) || column.kind === 'straight') return isSelected(id)
  return keySelected(cardKeyOf(id))
}

function cardDimmed(column: HandColumn, id: string): boolean {
  if (columnExpanded(column) || column.kind === 'straight') return dimCard(id)
  return keyDimmed(cardKeyOf(id))
}

/** 折叠态点顺子列：循环切换到下一条合法组合并整条选中；普通列维持原逻辑 */
function onCardClick(column: HandColumn, id: string): void {
  if (!props.interactive) return
  if (columnExpanded(column)) {
    toggleCard(id)
    return
  }
  if (column.kind === 'straight') {
    const variants = straightVariants.value.get(column.key) || [column.ids]
    const current = straightVariantIndex.value[column.key] ?? -1
    const next = (current + 1) % variants.length
    straightVariantIndex.value = { ...straightVariantIndex.value, [column.key]: next }
    emit('update:selected', [...variants[next]])
    return
  }
  toggleKey(cardKeyOf(id))
}

function dealStyle(index: number): Record<string, string> | undefined {
  if (!props.dealing) return undefined
  return { animationDelay: `${Math.min(index * 45, 500)}ms` }
}

/** 中文牌名 + 列总张数（05 §4.5.4 / §8） */
function cardButtonLabel(id: string, count: number): string {
  const alt = cardInfo(id).alt
  return count > 1 ? `${alt}，共 ${count} 张` : alt
}

function countAriaLabel(column: HandColumn): string {
  const alt = cardInfo(column.ids[0]).alt
  const action = isExpanded(column.key) ? '折叠' : '展开'
  return `${alt} 共 ${column.ids.length} 张，点击${action}`
}

function focusCard(step: number): void {
  const buttons = Array.from(
    container.value?.querySelectorAll<HTMLElement>('[data-hand-card]') || []
  )
  if (!buttons.length) return
  const current = buttons.indexOf(document.activeElement as HTMLElement)
  const next = (current < 0 ? 0 : current + step + buttons.length) % buttons.length
  buttons[next]?.focus()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    emit('update:selected', [])
    expanded.value = []
    return
  }
  if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
    event.preventDefault()
    focusCard(event.key === 'ArrowRight' ? 1 : -1)
    return
  }
  if (event.key === 'Enter' && props.selected.length > 0) {
    // Enter = 提交；没选牌时交给原生 click 做「选中」
    event.preventDefault()
    emit('submit')
  }
}

function measureLayout(): void {
  if (typeof window !== 'undefined') viewportWidth.value = window.innerWidth
  if (container.value) containerWidth.value = container.value.clientWidth
}

let resizeObserver: ResizeObserver | null = null

onMounted(() => {
  measureLayout()
  window.addEventListener('resize', measureLayout, { passive: true })
  if (typeof ResizeObserver !== 'undefined' && container.value) {
    resizeObserver = new ResizeObserver(measureLayout)
    resizeObserver.observe(container.value)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', measureLayout)
  resizeObserver?.disconnect()
  resizeObserver = null
})

watch(
  () => props.sortMode,
  () => {
    expanded.value = []
  }
)

/** 进入/退出整理态：收起展开列、重置顺子组合游标、丢弃已不在手牌的选中 ID */
watch(
  () => props.organized,
  () => {
    expanded.value = []
    straightVariantIndex.value = {}
    const hand = new Set(props.cards)
    const next = props.selected.filter((id) => hand.has(id))
    if (next.length !== props.selected.length) emit('update:selected', next)
  }
)
</script>

<template>
  <div class="flex min-h-0 w-full min-w-0 flex-col">
    <div v-if="showHeader" class="flex items-center justify-between gap-2 px-1">
      <p class="text-[10px] tracking-[0.18em] text-ink-300/55">
        手牌 {{ cards.length }} 张
        <span v-if="selected.length" class="ml-1 text-gold-300">已选 {{ selected.length }}</span>
      </p>
      <div class="flex items-center gap-1" role="group" aria-label="手牌排序">
        <button
          v-if="canSortByTrump"
          type="button"
          class="sort-chip"
          :class="sortMode === 'trump' ? 'sort-chip-on' : ''"
          :aria-pressed="sortMode === 'trump'"
          title="主牌归拢在最左，组内主花色靠左"
          @click="emit('update:sortMode', 'trump')"
        >
          主牌
        </button>
        <button
          type="button"
          class="sort-chip"
          :class="sortMode === 'rank' ? 'sort-chip-on' : ''"
          :aria-pressed="sortMode === 'rank'"
          @click="emit('update:sortMode', 'rank')"
        >
          点数
        </button>
        <button
          type="button"
          class="sort-chip"
          :class="sortMode === 'suit' ? 'sort-chip-on' : ''"
          :aria-pressed="sortMode === 'suit'"
          @click="emit('update:sortMode', 'suit')"
        >
          花色
        </button>
      </div>
    </div>

    <div
      ref="container"
      class="hand-columns"
      :style="handStyle"
      role="group"
      aria-label="手牌，方向键移动，空格选中，回车出牌，Esc 取消"
      @keydown="onKeydown"
    >
      <div
        v-for="(row, rowIndex) in columnRows"
        :key="`row-${rowIndex}`"
        class="hand-column-row"
        :style="{ '--hand-col-pitch': `${row.pitch}px` }"
      >
        <div
          v-for="(column, columnIndex) in row.columns"
          :key="`${dealToken}-${column.key}`"
          class="hand-column"
          :data-column-kind="column.kind"
          :class="dealing ? 'animate-deal' : ''"
          :style="dealStyle(columnOrder.get(column.key) ?? 0)"
        >
          <div class="hand-column-stack" :style="columnStackStyle(visibleIds(column).length)">
            <button
              v-for="(id, cardIndex) in visibleIds(column)"
              :key="`${dealToken}-${column.key}-${id}`"
              type="button"
              data-hand-card
              :data-card-id="id"
              class="hand-card-btn hand-column-card"
              :class="interactive ? 'hand-card-live' : 'hand-card-static'"
              :style="cardStyle(cardIndex, columnIndex)"
              :aria-pressed="cardSelected(column, id)"
              :aria-label="cardButtonLabel(id, column.ids.length)"
              @click="onCardClick(column, id)"
            >
              <CardFace
                :card-key="id"
                :width="cardWidthPx"
                :selected="cardSelected(column, id)"
                :dim="false"
                :gold="isGold(cardKeyOf(id))"
                eager
              >
                <!-- 不可用牌：不透明暗色遮罩（不降整卡 opacity，叠放时下层牌面不透出） -->
                <span
                  v-if="cardDimmed(column, id)"
                  class="hand-card-dim absolute inset-0 rounded-[5px]"
                  aria-hidden="true"
                />
                <span class="absolute right-0 top-0 flex flex-col items-end gap-0.5 p-0.5">
                  <CardBadge
                    v-if="isWild(cardKeyOf(id))"
                    variant="wild"
                    text="配"
                    title="逢人配（红桃级牌）：可代除王外任意牌，所代牌由服务端播报"
                  />
                  <CardBadge
                    v-if="brightCards.includes(id)"
                    variant="bright"
                    text="亮"
                    title="明亮：亮出牌面"
                  />
                  <CardBadge
                    v-if="dimCards.includes(id)"
                    variant="dim"
                    text="暗"
                    title="暗亮：只报张数"
                  />
                </span>
                <span
                  v-if="scoreChip(cardKeyOf(id))"
                  class="absolute bottom-0.5 left-0.5"
                >
                  <CardBadge
                    variant="score"
                    :text="chipText(cardKeyOf(id))"
                    :sign="chipSign(cardKeyOf(id))"
                    :title="cardKeyOf(id) === 'C10' ? '变压器：倍数牌' : '分牌'"
                  />
                </span>
              </CardFace>
            </button>
          </div>

          <!-- 数量角标：>5 张时显示，独立 DOM，点击只展开/收起，不改变选中 -->
          <button
            v-if="column.ids.length > HAND_COLUMN_VISIBLE_LIMIT"
            type="button"
            class="hand-count"
            :aria-expanded="isExpanded(column.key)"
            :aria-label="countAriaLabel(column)"
            @click.stop="toggleExpand(column.key)"
          >
            ×{{ column.ids.length }}
          </button>
        </div>
      </div>

      <p v-if="!columns.length" class="px-3 py-6 text-[12px] text-ink-300/50">
        暂无手牌
      </p>
    </div>
  </div>
</template>
