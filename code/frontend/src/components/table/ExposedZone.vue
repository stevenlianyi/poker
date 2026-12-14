<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import CardBadge from './CardBadge.vue'
import CardFace from '../CardFace.vue'
import type { ExposedScoreCard, ExposedView, RevealView, SeatView, TributeView, TrickView } from '../../types'

/**
 * 四方位摊牌区（05 §4.5.5，三族通用）。
 *
 * 摆在内层出牌矩形里：对家上 / 左家左 / 右家右 / 自己下，圆心给余牌数与第 M 墩。
 * 每席摊**服务端公开**的牌：已打出（`exposed.played_by_seat`）+ 已收（`captured_by_seat`），
 * 另把族内已有明牌来源挂进来——拱猪明亮牌（`seats[].bright_cards`）、掼蛋贡牌/还贡
 * （`tribute`）、双扣底牌（`result.detail.bottom.cards`）。
 *
 * 红线：只消费服务端字段，他人手牌永不出现；暗亮只给「暗 ×n」计数（07 §2.5.1）。
 */
const props = withDefaults(
  defineProps<{
    seats: SeatView[]
    /** 视角座位：观战时是被关注者（05 §4.5.1「以被关注者为底边本家」） */
    lookSeat?: number | null
    exposed?: ExposedView | null
    trick?: TrickView | null
    turn?: number | null
    reveal?: RevealView | null
    /** 掼蛋：贡牌 / 还贡（服务端 `tribute`） */
    tribute?: TributeView | null
    /** 升级(双扣)：结算后公开的底牌牌面（`detail.bottom.cards`） */
    bottomCards?: string[]
    /** 底牌归属：庄家 */
    dealerSeat?: number | null
    /** 固定摊牌宽度（px）；不传则走断点 40/34（手机端传 44，05 §7 不压缩） */
    cardWidth?: number
    /**
     * 网格版式：`grid` 是桌面三行（对家上 / 左家左 / 右家右 / 自己下）；
     * `compact` 是手机横屏两行（左上对家右 / 自己 + 圆心），只为在 667×375 里
     * 保住 44px 牌面的完整高度，方位语义不变。
     */
    layout?: 'grid' | 'compact'
  }>(),
  {
    lookSeat: null,
    exposed: null,
    trick: null,
    turn: null,
    reveal: null,
    tribute: null,
    bottomCards: () => [],
    dealerSeat: null,
    cardWidth: 0,
    layout: 'grid'
  }
)

interface Badge {
  text: string
  title: string
  variant: 'bright' | 'dim' | 'score' | 'count' | 'trump' | 'wild'
  sign?: 'plus' | 'minus' | 'none'
}

interface ZoneCard {
  card: string
  badges: Badge[]
  /** 分牌（猪/羊/红桃/变压器、双扣 5/10/K）：加金边，且永不被折叠 */
  prominent: boolean
}

interface Zone {
  key: string
  area: string
  seat: number
  name: string
  occupied: boolean
  isTurn: boolean
  playedCount: number
  capturedCount: number
  dimCount: number
  cards: ZoneCard[]
  /** 因放不下而折叠的早期牌数（只折叠最早打出的，保留最近的） */
  folded: number
}

const emptyExposed: ExposedView = {
  played_by_seat: [[], [], [], []],
  captured_by_seat: [[], [], [], []],
  played_counts: [0, 0, 0, 0],
  captured_counts: [0, 0, 0, 0],
  score_cards: []
}

const view = computed<ExposedView>(() => props.exposed || emptyExposed)

const scoreBySeat = computed(() => {
  const map = new Map<number, Map<string, ExposedScoreCard>>()
  for (const item of view.value.score_cards || []) {
    const seat = Number(item.seat)
    if (!map.has(seat)) map.set(seat, new Map())
    map.get(seat)?.set(item.card, item)
  }
  return map
})

/** 贡牌 / 还贡按「收到者」归位（掼蛋：换手不是打出）；角标按来源清单取「贡」「还」 */
const tributeBySeat = computed(() => {
  const map = new Map<number, Map<string, string>>()
  const put = (rows: Array<{ to_seat: number; card: string | null }>, text: string) => {
    for (const row of rows) {
      if (!row.card) continue
      const seat = Number(row.to_seat)
      if (!map.has(seat)) map.set(seat, new Map())
      map.get(seat)?.set(String(row.card), text)
    }
  }
  put(props.tribute?.tributed || [], '贡')
  put(props.tribute?.returned || [], '还')
  return map
})

const bottomSet = computed(() => new Set(props.bottomCards || []))

function scoreText(item: ExposedScoreCard): string {
  if (item.kind === 'transformer') return '变压器'
  const points = Number(item.points || 0)
  const sign = points > 0 ? '+' : points < 0 ? '−' : ''
  if (item.kind === 'point') return `${sign}${Math.abs(points)}`
  return `${item.label} ${sign}${Math.abs(points)}`
}

function badgesOf(seat: number, card: string, bright: Set<string>): Badge[] {
  const badges: Badge[] = []
  const score = scoreBySeat.value.get(seat)?.get(card)
  if (score) {
    const points = Number(score.points || 0)
    badges.push({
      variant: 'score',
      text: scoreText(score),
      sign: points > 0 ? 'plus' : points < 0 ? 'minus' : 'none',
      title: `${score.kind === 'transformer' ? '变压器：倍数牌' : `${score.label}：基础分 ${points}`}（收到者：${nameOf(seat)}）`
    })
  }
  if (bright.has(card)) {
    badges.push({ variant: 'bright', text: '亮', title: '明亮：亮出牌面' })
  }
  const gift = tributeBySeat.value.get(seat)?.get(card)
  if (gift) {
    badges.push({ variant: 'bright', text: gift, title: gift === '贡' ? '进贡到手' : '还贡到手' })
  }
  if (bottomSet.value.has(card)) {
    badges.push({ variant: 'trump', text: '底', title: '底牌（结算公开）' })
  }
  return badges
}

function nameOf(seat: number): string {
  const view = props.seats[seat]
  if (!view || !view.occupied) return `座位${seat + 1}`
  return view.display_name || `座位${seat + 1}`
}

/* 每格能放几张：按格子实测宽高算「一行几张 × 几行」。
 * 超出的部分折叠**最早打出**的牌，只留最近的（格子里显式标 `+N`）。 */
const zoneRoot = ref<HTMLElement | null>(null)
const capacity = ref<Record<string, number>>({})
const CARD_GAP = 2
const CARD_ASPECT = 1.4
const LABEL_HEIGHT = 18
/** 摊牌区牌宽：比手牌小一档，格子能多放几张（牌面太小反而看不清，40/34 是底线） */
const CARD_WIDTH_LG = 40
const CARD_WIDTH_SM = 34
let capacityObserver: ResizeObserver | null = null

/** 当前牌宽：显式传值优先（手机端 44px），否则按断点 40/34 */
const resolvedCardWidth = computed(() =>
  props.cardWidth > 0
    ? Math.max(44, props.cardWidth)
    : window.innerWidth >= 768
      ? CARD_WIDTH_LG
      : CARD_WIDTH_SM
)

const compact = computed(() => props.layout === 'compact')

function recomputeCapacity(): void {
  const root = zoneRoot.value
  if (!root) return
  /* 紧凑版式每席只有一行牌，靠横向滚动看全（不折叠、不出 `+N`），不用算容量 */
  if (compact.value) {
    if (Object.keys(capacity.value).length) capacity.value = {}
    return
  }
  const cardWidth = resolvedCardWidth.value
  const cardHeight = Math.round(cardWidth * CARD_ASPECT)
  const next: Record<string, number> = {}
  root.querySelectorAll<HTMLElement>('.exposed-slot').forEach((slot) => {
    const key = ['top', 'left', 'right', 'self'].find((item) => slot.classList.contains(`exposed-${item}`))
    if (!key) return
    const perRow = Math.max(1, Math.floor((slot.clientWidth + CARD_GAP) / (cardWidth + CARD_GAP)))
    const rows = Math.max(1, Math.floor((slot.clientHeight - LABEL_HEIGHT + CARD_GAP) / (cardHeight + CARD_GAP)))
    next[key] = perRow * rows
  })
  capacity.value = next
}

onMounted(() => {
  recomputeCapacity()
  if (!zoneRoot.value) return
  capacityObserver = new ResizeObserver(() => recomputeCapacity())
  capacityObserver.observe(zoneRoot.value)
  window.addEventListener('resize', recomputeCapacity)
})

/** 显式牌宽变化（两端切换 / 断点变化）后重算每格容量 */
watch(resolvedCardWidth, () => {
  recomputeCapacity()
  window.setTimeout(recomputeCapacity, 30)
})

onBeforeUnmount(() => {
  capacityObserver?.disconnect()
  capacityObserver = null
  window.removeEventListener('resize', recomputeCapacity)
})

const zones = computed<Zone[]>(() => {
  const base = props.lookSeat === null || props.lookSeat === undefined ? 0 : props.lookSeat
  const order = [
    { key: 'self', area: 'exposed-self', seat: base },
    { key: 'right', area: 'exposed-right', seat: (base + 1) % 4 },
    { key: 'top', area: 'exposed-top', seat: (base + 2) % 4 },
    { key: 'left', area: 'exposed-left', seat: (base + 3) % 4 }
  ]
  return order.map((slot) => {
    const seatView = props.seats[slot.seat]
    const name = nameOf(slot.seat)
    const occupied = Boolean(seatView?.occupied)
    const bright = new Set(seatView?.bright_cards || [])
    const played = view.value.played_by_seat[slot.seat] || []
    const captured = view.value.captured_by_seat[slot.seat] || []
    const cards: string[] = []
    for (const card of [...played, ...captured]) {
      if (!cards.includes(card)) cards.push(card)
    }
    // 掼蛋贡牌 / 双扣底牌不在「已打出 / 已收」里，单独补进来
    const extras: string[] = []
    for (const [card] of tributeBySeat.value.get(slot.seat) || []) extras.push(card)
    if (props.dealerSeat === slot.seat) {
      for (const card of props.bottomCards || []) extras.push(card)
    }
    for (const card of extras) {
      if (!cards.includes(card)) cards.push(card)
    }
    // 分牌（猪/羊/红桃/变压器等）优先占位：容量不够时只折叠普通牌，分牌一张都不藏
    const marked = new Set(cards.filter((card) => scoreBySeat.value.get(slot.seat)?.has(card)))
    const cap = capacity.value[slot.key] || 0
    let shown = cards
    if (cap && cards.length > cap) {
      // 行首的 `+N` 计数也占一格，先让出位置，避免末张被挤到第二行只露半截
      const budget = Math.max(1, cap - 1)
      const others = cards.filter((card) => !marked.has(card))
      const roomForOthers = Math.max(0, budget - marked.size)
      const keptOthers = new Set(others.slice(Math.max(0, others.length - roomForOthers)))
      shown = cards.filter((card) => marked.has(card) || keptOthers.has(card))
    }
    return {
      key: slot.key,
      area: slot.area,
      seat: slot.seat,
      name,
      occupied,
      isTurn: props.turn === slot.seat,
      playedCount: view.value.played_counts[slot.seat] || played.length,
      capturedCount: view.value.captured_counts[slot.seat] || captured.length,
      dimCount: seatView?.reveal?.dim || 0,
      cards: shown.map((card) => ({
        card,
        badges: badgesOf(slot.seat, card, bright),
        prominent: marked.has(card)
      })),
      folded: cards.length - shown.length
    }
  })
})

const remainingCards = computed(() =>
  props.seats.reduce((total, seat) => total + (seat.occupied ? seat.hand_count : 0), 0)
)
const trickNo = computed(() => props.trick?.trick_no ?? 0)
const revealText = computed(() => {
  if (!props.reveal || !props.reveal.open) return ''
  return `已亮 ${props.reveal.revealed_total} 张`
})
const roleOf = (zone: Zone): string => (zone.key === 'self' ? '自己' : zone.key === 'top' ? '对家' : zone.key === 'left' ? '左家' : '右家')
</script>

<template>
  <div ref="zoneRoot" class="exposed-zone" :class="compact ? 'exposed-zone-compact' : ''">
    <div
      v-for="zone in zones"
      :key="zone.key"
      class="exposed-slot"
      :class="[zone.area, zone.occupied ? '' : 'exposed-slot-empty', zone.isTurn ? 'exposed-slot-turn' : '']"
    >
      <p class="exposed-label" :title="`${roleOf(zone)} · ${zone.name}`">
        <span class="truncate">{{ zone.name }}</span>
        <span class="exposed-counts">
          出 {{ zone.playedCount }}
          <span class="text-ink-300/35">/</span>
          收 {{ zone.capturedCount }}
        </span>
        <span v-if="zone.dimCount > 0" class="text-amber-400/90" title="暗亮：只报张数，不出牌面">
          暗 ×{{ zone.dimCount }}
        </span>
      </p>

      <div v-if="zone.cards.length" class="exposed-cards">
        <span
          v-if="zone.folded > 0"
          class="exposed-folded"
          :title="`放不下，已折叠最早打出的 ${zone.folded} 张（完整牌面看结算）`"
        >
          +{{ zone.folded }}
        </span>
        <div
          v-for="item in zone.cards"
          :key="`${zone.seat}-${item.card}`"
          class="relative"
          :class="item.prominent ? 'exposed-card-score' : ''"
        >
          <CardFace
            :card-key="item.card"
            :width="cardWidth"
            :width-class="cardWidth > 0 ? '' : 'w-[34px] md:w-[40px]'"
            :dim="!item.prominent"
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
    </div>

    <div class="exposed-center">
      <span class="exposed-center-value">{{ remainingCards }}</span>
      <span class="exposed-center-label">
        {{ revealText || `第 ${trickNo || '—'} 墩` }}
      </span>
    </div>
  </div>
</template>
