<script setup lang="ts">
import { computed, ref } from 'vue'

import CardBadge from './CardBadge.vue'
import CardFace from '../CardFace.vue'
import type { HandSortMode } from '../../utils/cards'
import { cardInfo, compareHandKeys, isTrumpKey, splitCardKey } from '../../utils/cards'
import type { TrumpView, WildView } from '../../types'

/**
 * 手牌（05 §4.5.4、§5.3）。
 *
 * - 默认点数降序 + 花色 `♠♥♣♦`；可切「按花色」；升级(双扣) 另有「主牌」档
 *   （主牌归拢在最左，组内主花色靠左）；排序只改显示，不改牌 ID；
 * - 同一 `card_key` 折叠为最多 2 张浅扇 + `×n`，点角标展开；**任何情况下都保留数量**；
 * - 升级(双扣)：主牌 / 级牌金框，无主局王牌金框（05 §4.5.2）；
 * - 掼蛋：级牌金框，红桃级牌（逢人配）额外 `badge-wild` 金虚线「配」，
 *   **永远显示原牌**，代哪张由服务端事件播报；
 * - 分牌角标只在拱猪手里出现（`scoreChips`），其他族不渲染；
 * - 选中 `translateY(-10px)` + `shadow-gold`；不可用牌 `opacity-45`；
 * - ←→ 移动焦点，Enter 提交、Space 选中/取消、Esc 清空。
 */
type SortMode = HandSortMode

interface CardGroup {
  key: string
  ids: string[]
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
  }>(),
  {
    sortMode: 'rank',
    selected: () => [],
    brightCards: () => [],
    dimCards: () => [],
    playable: () => [],
    interactive: true,
    dealing: false,
    dealToken: 0,
    trump: null,
    wild: null,
    scoreChips: false,
    showHeader: true,
    cardWidth: 0
  }
)

const emit = defineEmits<{
  (event: 'update:selected', value: string[]): void
  (event: 'update:sortMode', value: SortMode): void
  (event: 'submit'): void
}>()

const expanded = ref<string[]>([])
const container = ref<HTMLElement | null>(null)

const playableSet = computed(() => new Set(props.playable))
const dimEnabled = computed(() => props.interactive && playableSet.value.size > 0)

/** 只有拿到服务端 `trump` 段（升级/双扣）才有「主牌」档与主牌金框 */
const canSortByTrump = computed(() => Boolean(props.trump))

/** 主牌 / 级牌金框（05 §4.5.2）：有主局看主花色与级牌，无主局只看王 */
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

const groups = computed<CardGroup[]>(() => {
  const map = new Map<string, string[]>()
  for (const id of props.cards) {
    const { key } = splitCardKey(id)
    const bucket = map.get(key)
    if (bucket) bucket.push(id)
    else map.set(key, [id])
  }
  const list: CardGroup[] = [...map.entries()].map(([key, ids]) => ({
    key,
    ids: [...ids].sort((left, right) => splitCardKey(left).deckIndex - splitCardKey(right).deckIndex)
  }))
  const view = props.trump
  list.sort((left, right) => compareHandKeys(left.key, right.key, props.sortMode, view))
  return list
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

function isExpanded(key: string): boolean {
  return expanded.value.includes(key)
}

function chipText(cardKey: string): string {
  return scoreChip(cardKey)?.text || ''
}

function chipSign(cardKey: string): 'plus' | 'minus' | 'none' {
  return scoreChip(cardKey)?.sign || 'none'
}

function toggleExpand(key: string): void {
  expanded.value = isExpanded(key)
    ? expanded.value.filter((item) => item !== key)
    : [...expanded.value, key]
}

function isSelected(id: string): boolean {
  return props.selected.includes(id)
}

function groupSelected(group: CardGroup): boolean {
  return group.ids.every((id) => isSelected(id))
}

function emitSelection(ids: string[], add: boolean): void {
  const next = props.selected.filter((id) => !ids.includes(id))
  if (add) next.push(...ids)
  emit('update:selected', next)
}

function toggleGroup(group: CardGroup): void {
  if (!props.interactive) return
  emitSelection(group.ids, !groupSelected(group))
}

function toggleCard(id: string): void {
  if (!props.interactive) return
  emitSelection([id], !isSelected(id))
}

function isDimmed(group: CardGroup): boolean {
  return dimEnabled.value && !group.ids.some((id) => playableSet.value.has(id))
}

function groupBright(group: CardGroup): string[] {
  return group.ids.filter((id) => props.brightCards.includes(id))
}

function groupDim(group: CardGroup): string[] {
  return group.ids.filter((id) => props.dimCards.includes(id))
}

function dealStyle(index: number): Record<string, string> | undefined {
  if (!props.dealing) return undefined
  return { animationDelay: `${Math.min(index * 45, 500)}ms` }
}

function cardButtonLabel(id: string, count: number): string {
  const alt = cardInfo(id).alt
  return count > 1 ? `${alt}，共 ${count} 张` : alt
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
</script>

<template>
  <div class="flex min-h-0 flex-col">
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
      class="hand-scroll"
      role="group"
      aria-label="手牌，方向键移动，空格选中，回车出牌，Esc 取消"
      @keydown="onKeydown"
    >
      <div
        v-for="(group, groupIndex) in groups"
        :key="`${dealToken}-${group.key}`"
        class="hand-group"
        :class="dealing ? 'animate-deal' : ''"
        :style="dealStyle(groupIndex)"
      >
        <!-- 折叠态：最多 2 张浅扇 + ×n（数量任何情况下都不隐藏） -->
        <template v-if="group.ids.length === 1 || !isExpanded(group.key)">
          <!-- 重复牌的第二张只做层叠提示，不进焦点链、不改变整组选中语义 -->
          <div
            v-if="group.ids.length > 1"
            class="hand-fan-back"
            aria-hidden="true"
          >
            <CardFace
              :card-key="group.ids[1]"
              :width="cardWidth"
              :selected="groupSelected(group)"
              :dim="isDimmed(group)"
              :gold="isGold(group.key)"
              eager
            />
          </div>
          <button
            type="button"
            data-hand-card
            class="hand-card-btn"
            :class="[
              interactive ? 'hand-card-live' : 'hand-card-static',
              group.ids.length > 1 ? 'hand-fan-front' : ''
            ]"
            :aria-pressed="groupSelected(group)"
            :aria-label="cardButtonLabel(group.ids[0], group.ids.length)"
            @click="toggleGroup(group)"
          >
            <CardFace
              :card-key="group.ids[0]"
              :width="cardWidth"
              :selected="groupSelected(group)"
              :dim="isDimmed(group)"
              :gold="isGold(group.key)"
              eager
            >
              <span class="absolute right-0 top-0 flex flex-col items-end gap-0.5 p-0.5">
                <CardBadge
                  v-if="isWild(group.key)"
                  variant="wild"
                  text="配"
                  title="逢人配（红桃级牌）：可代除王外任意牌，所代牌由服务端播报"
                />
                <CardBadge
                  v-for="id in groupBright(group)"
                  :key="`b-${id}`"
                  variant="bright"
                  text="亮"
                  title="明亮：亮出牌面"
                />
                <CardBadge
                  v-for="id in groupDim(group)"
                  :key="`d-${id}`"
                  variant="dim"
                  text="暗"
                  title="暗亮：只报张数"
                />
              </span>
              <span
                v-if="scoreChip(group.key)"
                class="absolute bottom-0.5 left-0.5"
              >
                <CardBadge
                  variant="score"
                  :text="chipText(group.key)"
                  :sign="chipSign(group.key)"
                  :title="group.key === 'C10' ? '变压器：倍数牌' : '分牌'"
                />
              </span>
            </CardFace>
          </button>
        </template>

        <!-- 展开态：每张单独可选，牌 ID 不丢 -->
        <template v-else>
          <button
            v-for="id in group.ids"
            :key="id"
            type="button"
            data-hand-card
            class="hand-card-btn"
            :class="interactive ? 'hand-card-live' : 'hand-card-static'"
            :aria-pressed="isSelected(id)"
            :aria-label="cardButtonLabel(id, group.ids.length)"
            @click="toggleCard(id)"
          >
            <CardFace
              :card-key="id"
              :width="cardWidth"
              :selected="isSelected(id)"
              :dim="isDimmed(group)"
              :gold="isGold(group.key)"
              eager
            >
              <span class="absolute right-0 top-0 flex flex-col items-end gap-0.5 p-0.5">
                <CardBadge
                  v-if="isWild(group.key)"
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
              <span v-if="scoreChip(group.key)" class="absolute bottom-0.5 left-0.5">
                <CardBadge
                  variant="score"
                  :text="chipText(group.key)"
                  :sign="chipSign(group.key)"
                />
              </span>
            </CardFace>
          </button>
        </template>

        <!-- 数量角标：独立 DOM，点击只展开/收起，不改变选中 -->
        <button
          v-if="group.ids.length > 1"
          type="button"
          class="hand-count"
          :aria-expanded="isExpanded(group.key)"
          :aria-label="`${cardInfo(group.key).alt} 共 ${group.ids.length} 张，点击${isExpanded(group.key) ? '折叠' : '展开'}`"
          @click.stop="toggleExpand(group.key)"
        >
          ×{{ group.ids.length }}
        </button>
      </div>

      <p v-if="!groups.length" class="px-3 py-6 text-[12px] text-ink-300/50">
        暂无手牌
      </p>
    </div>
  </div>
</template>
