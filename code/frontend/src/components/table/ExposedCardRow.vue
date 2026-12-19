<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import CardBadge from './CardBadge.vue'
import CardFace from '../CardFace.vue'
import { layoutScoreRow } from '../../utils/scoreRow'

/**
 * 摊牌区的一张牌卡行（05 §4.5.5）。
 *
 * - 桌面 grid 版式保持 `flex-wrap` 折行（U3 口径）；
 * - 手机 compact 版式传 `stack`：按容器实测宽度在「并排」与「横向叠放」之间切换，
 *   逐张至少露出左上角牌名，不横向滚动、不增加高度；
 * - 牌宽由父级传入（手机 44px），叠放只压缩列间步距，不压缩牌宽。
 */
interface RowBadge {
  text: string
  title: string
  variant: 'bright' | 'dim' | 'score' | 'count' | 'trump' | 'wild'
  sign?: 'plus' | 'minus' | 'none'
}

interface RowCard {
  card: string
  badges: RowBadge[]
  prominent: boolean
  highlight: boolean
}

const props = withDefaults(
  defineProps<{
    items: RowCard[]
    /** 固定牌宽（px）；>0 时卡片使用该宽度，叠放计算也按它 */
    cardWidth?: number
    /** 根节点类名（桌面 `exposed-cards` / `exposed-extras`） */
    rowClass?: string
    /** compact 横向叠放（容器实测宽度决定步距） */
    stack?: boolean
    /** 最小步距覆盖（compact 用） */
    minStep?: number
  }>(),
  {
    cardWidth: 0,
    rowClass: 'exposed-cards',
    stack: false,
    minStep: 0
  }
)

const areaEl = ref<HTMLElement | null>(null)
const containerWidth = ref(0)

const effectiveCardWidth = computed(() =>
  props.cardWidth > 0 ? Math.max(44, props.cardWidth) : 40
)
/** 小牌只露左上 1/4（当前摊牌 40/44px 全走角标模式；≥56px 恢复整张牌面） */
const cornerCards = computed(() => effectiveCardWidth.value < 56)

const layout = computed(() =>
  props.stack
    ? layoutScoreRow(
        containerWidth.value,
        effectiveCardWidth.value,
        props.items.length,
        2,
        props.minStep
      )
    : { overlap: false, step: effectiveCardWidth.value, width: 0 }
)

const rowStyle = computed<Record<string, string>>(() => {
  const style: Record<string, string> = {}
  if (props.stack && props.minStep > 0 && props.items.length > 0) {
    const minStep = Math.max(8, props.minStep)
    style['min-width'] = `${effectiveCardWidth.value + (props.items.length - 1) * minStep}px`
  }
  if (!layout.value.overlap) return style
  style['--exposed-step'] = `${layout.value.step}px`
  style['--exposed-card-width'] = `${effectiveCardWidth.value}px`
  return style
})

function measure(): void {
  const area = areaEl.value
  if (!area) return
  const width = Math.floor(area.getBoundingClientRect().width || area.clientWidth || 0)
  if (width > 0) containerWidth.value = width
}

let resizeObserver: ResizeObserver | null = null

onMounted(() => {
  if (!props.stack) return
  measure()
  if (typeof ResizeObserver !== 'undefined' && areaEl.value) {
    resizeObserver = new ResizeObserver(measure)
    resizeObserver.observe(areaEl.value)
  }
  if (typeof window !== 'undefined') window.addEventListener('resize', measure, { passive: true })
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  if (typeof window !== 'undefined') window.removeEventListener('resize', measure)
})

watch(
  () => [props.stack, props.items.length, props.items.map((item) => item.card).join('|'), props.cardWidth] as const,
  () => {
    if (!props.stack) return
    measure()
  }
)
</script>

<template>
  <div
    ref="areaEl"
    :class="[rowClass, layout.overlap ? 'exposed-row-overlap' : '']"
    :style="rowStyle"
  >
    <div
      v-for="item in items"
      :key="item.card"
      class="exposed-row-item relative"
      :class="item.prominent ? 'exposed-card-score' : ''"
    >
      <CardFace
        :card-key="item.card"
        :width="cardWidth"
        :width-class="cardWidth > 0 ? '' : 'w-[34px] md:w-[40px]'"
        :corner="cornerCards"
        :highlight="item.highlight"
      />
      <span class="pointer-events-none absolute inset-x-0 bottom-0 flex flex-wrap items-end justify-center gap-[2px] p-[1px]">
        <CardBadge
          v-for="badge in item.badges"
          :key="`${badge.variant}-${badge.text}`"
          :variant="badge.variant"
          :text="badge.text"
          :sign="badge.sign || 'none'"
          :title="badge.title"
        />
      </span>
    </div>
  </div>
</template>
