<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import CardBadge from './CardBadge.vue'
import CardFace from '../CardFace.vue'
import type { ExposedScoreCard } from '../../types'
import { cardInfo } from '../../utils/cards'
import { layoutScoreRow } from '../../utils/scoreRow'

/**
 * 拱猪分牌行（05 §4.5.5，U4）：自家「我的收获」与各席已收分牌共用。
 *
 * - 只显示分牌（猪 / 羊 / 变压器 / 计分红桃），非分牌不渲染；分值、正负号、
 *   「变」与中文 title 全部沿用服务端 `exposed.score_cards`，不在本地算分。
 * - 默认并排完整牌面；容器实测宽度不足时由 `layoutScoreRow` 计算步距，
 *   改为横向叠放（后一张压前一张右侧，逐张至少露出左上角牌名），不横滚、不换行；
 *   `stacked` 时始终叠放、步距取 `minStep`，只露牌角以压缩宽度。
 * - 分牌已单独成行，牌面不再叠分值角标（分值仍在 aria-label 里可读）；
 *   明亮的分牌仍带 `badge-reveal`「亮」；暗亮未公开牌面不会出现在这里。
 */
const props = withDefaults(
  defineProps<{
    items: ExposedScoreCard[]
    /** 固定牌宽（px）；不传则与摊牌一致走 34/40 断点 */
    cardWidth?: number
    /** 行标签（自家收获行传「我的收获」） */
    label?: string
    /** 收到者昵称：写进角标 title / aria，明确归属 */
    ownerName?: string
    /** 该席明亮牌牌面：同一张分牌不再在明亮行重复渲染 */
    brightCards?: string[]
    /** 自家收获行样式（独立于本轮出牌行） */
    harvest?: boolean
    /** 最小横向步距覆盖（手机 compact 分组并排时；0/不传走牌宽 40% 且不小于 12px） */
    minStep?: number
    /** 始终叠放只露牌角（拱猪收牌省宽度） */
    stacked?: boolean
  }>(),
  {
    cardWidth: 0,
    label: '',
    ownerName: '',
    brightCards: () => [],
    harvest: false,
    minStep: 0,
    stacked: false
  }
)

const SCORE_KINDS = new Set(['pig', 'sheep', 'transformer', 'heart'])

const visible = computed(() =>
  (props.items || []).filter((item) => SCORE_KINDS.has(String(item.kind)))
)
const brightSet = computed(() => new Set((props.brightCards || []).map(String)))

const areaEl = ref<HTMLElement | null>(null)
const containerWidth = ref(0)
const measuredCardWidth = ref(0)

/** 传入固定牌宽时用传入值（CardFace 最小 44px）；否则用 DOM 实测的响应式牌宽 */
const effectiveCardWidth = computed(() =>
  props.cardWidth > 0 ? Math.max(44, props.cardWidth) : measuredCardWidth.value
)
/** 分牌行的小牌同样走左上 1/4 角标模式（默认 34/40px；手机 44px） */
const cornerCards = computed(() => {
  const width = props.cardWidth > 0 ? props.cardWidth : measuredCardWidth.value || 40
  return width < 56
})

const layout = computed(() =>
  layoutScoreRow(
    containerWidth.value,
    effectiveCardWidth.value,
    visible.value.length,
    undefined,
    props.minStep,
    props.stacked
  )
)
const overlap = computed(() => layout.value.overlap)

/** compact 分组的最小宽度：整行不得把某组压到会裁掉左上角牌名的地步 */
const rootStyle = computed<Record<string, string>>(() => {
  const style: Record<string, string> = {}
  if (props.minStep <= 0 || visible.value.length <= 0) return style
  const minStep = Math.max(8, props.minStep)
  const width = effectiveCardWidth.value + (visible.value.length - 1) * minStep
  style['min-width'] = `${width}px`
  return style
})

const cardsStyle = computed(() => {
  const style: Record<string, string> = {}
  if (!layout.value.overlap) return style
  style.width = `${layout.value.width}px`
  style['--score-step'] = `${layout.value.step}px`
  style['--score-card-width'] = `${effectiveCardWidth.value}px`
  return style
})

function measure(): void {
  const area = areaEl.value
  if (!area) return
  const width = Math.floor(area.getBoundingClientRect().width || area.clientWidth || 0)
  if (width > 0) containerWidth.value = width
  const first = area.querySelector<HTMLElement>('.score-row-item')
  const cardWidth = first ? Math.floor(first.getBoundingClientRect().width || first.offsetWidth || 0) : 0
  if (cardWidth > 0) measuredCardWidth.value = cardWidth
}

let resizeObserver: ResizeObserver | null = null

function onResize(): void {
  measure()
}

onMounted(() => {
  measure()
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => measure())
    if (areaEl.value) resizeObserver.observe(areaEl.value)
  }
  if (typeof window !== 'undefined') window.addEventListener('resize', onResize, { passive: true })
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  if (typeof window !== 'undefined') window.removeEventListener('resize', onResize)
})

watch(
  () => [visible.value.length, visible.value.map((item) => String(item.card)).join('|'), props.cardWidth] as const,
  async () => {
    await nextTick()
    measure()
  }
)

function cardName(card: string): string {
  return cardInfo(String(card)).alt
}

function ariaOf(item: ExposedScoreCard): string {
  const name = cardName(item.card)
  if (item.kind === 'transformer') return `${name} 变压器`
  const points = Number(item.points || 0)
  const sign = points > 0 ? '+' : points < 0 ? '−' : ''
  const label = item.label && item.label !== name ? ` ${item.label}` : ''
  return `${name}${label} ${sign}${Math.abs(points)}`.trim()
}
</script>

<template>
  <div
    v-if="visible.length"
    class="score-row"
    :class="[harvest ? 'exposed-harvest' : 'exposed-score-row']"
    :data-row="harvest ? 'harvest' : 'captured'"
    :style="rootStyle"
  >
    <span v-if="label" class="score-row-label">{{ label }}</span>
    <div ref="areaEl" class="score-row-area">
      <div
        class="score-row-cards"
        :class="overlap ? 'score-row-cards-overlap' : ''"
        :style="cardsStyle"
      >
        <div
          v-for="item in visible"
          :key="`${item.card}-${item.kind}`"
          class="score-row-item exposed-card-score"
          role="group"
          :aria-label="ariaOf(item)"
        >
          <CardFace
            :card-key="item.card"
            :width="cardWidth"
            :width-class="cardWidth > 0 ? '' : 'w-[34px] md:w-[40px]'"
            :corner="cornerCards"
          />
          <span
            v-if="brightSet.has(String(item.card))"
            class="pointer-events-none absolute inset-x-0 bottom-0 flex flex-wrap items-end justify-center gap-[2px] p-[1px]"
          >
            <CardBadge variant="bright" text="亮" title="明亮：亮出牌面" />
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
