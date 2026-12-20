<script setup lang="ts">
import { computed } from 'vue'

import CardBadge from './CardBadge.vue'
import CardFace from '../CardFace.vue'
import ExposedCardRow from './ExposedCardRow.vue'
import ScoreCardRow from './ScoreCardRow.vue'
import type { ExposedScoreCard, ExposedView, RevealView, SeatView, TributeView, TrickView } from '../../types'

/**
 * 四方位摊牌区（05 §4.5.5，三族通用；只显示最后一轮）。
 *
 * 摆在内层出牌矩形里：对家上 / 左家左 / 右家右 / 自己下，圆心给余牌数与第 M 墩。
 * 每席只显示本轮**最后一次动作**：当前墩有动作时显示当前墩各席动作；当前墩为空
 * （刚结算）时显示最近一墩（`lastTrick`：事件优先，缺失由快照 `last_trick` 兜底）。
 * 掼蛋本轮已过的座位只显示 `.exposed-pass`「过」，不再显示其更早出牌；新一墩首个
 * `event.played` 到达即整轮替换。
 *
 * 专属行不混入最后一轮：拱猪明亮牌（`seats[].bright_cards`）、分牌归属（以收到者为准）、
 * 掼蛋贡牌/还贡（`tribute`，仅贡牌阶段 `open` 时显示）、双扣底牌（`bottomCards` + 庄家）
 * 各自按归属显示。
 * 整局累计 `exposed.played_by_seat` / `captured_by_seat` 不再铺在牌桌（仍供结算/回放）。
 *
 * 红线：只消费服务端字段，他人手牌永不出现；暗亮只给「暗 ×n」计数（07 §2.5.1）。
 */
const props = withDefaults(
  defineProps<{
    seats: SeatView[]
    /** 视角座位：观战时是被关注者（05 §4.5.1「以被关注者为底边本家」） */
    lookSeat?: number | null
    /** 分牌归属（`exposed.score_cards`）与专属行数据源；不再使用累计出/收牌面 */
    exposed?: ExposedView | null
    trick?: TrickView | null
    /** 最近一墩（store `recentTrick`：事件 `lastTrick` 优先，缺失时快照 `last_trick`） */
    lastTrick?: TrickView | null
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
    /** 玩法族标识：拱猪才渲染「我的收获」行与各席已收分牌行（U4，05 §4.5.5） */
    family?: string
    /**
     * 网格版式：`grid` 是桌面三行（对家上 / 左家左 / 右家右 / 自己下）；
     * `compact` 是手机横屏单行（左 / 对 / 自己 / 圆心 / 右）+ 专属行一条，
     * 只为在 667×375 里保住 44px 牌面的完整高度，方位语义不变。
     */
    layout?: 'grid' | 'compact'
  }>(),
  {
    lookSeat: null,
    exposed: null,
    trick: null,
    lastTrick: null,
    turn: null,
    reveal: null,
    tribute: null,
    bottomCards: () => [],
    dealerSeat: null,
    cardWidth: 0,
    family: '',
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
  /** 分牌（猪/羊/红桃/变压器、双扣 5/10/K）：金边，永不被折叠 */
  prominent: boolean
  /** 本墩最后一张（05 §4.5.5：`ring-1 ring-gold-300`） */
  highlight: boolean
}

interface Zone {
  key: string
  area: string
  seat: number
  name: string
  occupied: boolean
  isTurn: boolean
  dimCount: number
  /** 掼蛋接风：该席是接风领出位（新一墩首手尚未打出） */
  relay: boolean
  /** 本轮已过（掼蛋）：只显示 `.exposed-pass`「过」 */
  passed: boolean
  /** 本轮最后一次出牌（已过座位为空，不显示其更早出牌） */
  playCards: ZoneCard[]
  /** 拱猪已收分牌（按收到者）：自家进「我的收获」行，他家按各自方位专属行 */
  scoreItems: ExposedScoreCard[]
  /** 该席明亮牌牌面：分牌上的「亮」角标沿用同一份数据 */
  brightCards: string[]
  /** 专属行：明亮牌 / 分牌归属 / 贡牌还贡 / 底牌（不混入最后一轮） */
  extras: ZoneCard[]
}

const emptyExposed: ExposedView = {
  played_by_seat: [[], [], [], []],
  captured_by_seat: [[], [], [], []],
  played_counts: [0, 0, 0, 0],
  captured_counts: [0, 0, 0, 0],
  score_cards: []
}

const view = computed<ExposedView>(() => props.exposed || emptyExposed)
/** 分牌行只属于拱猪；升级(双扣)/掼蛋不渲染（05 §4.5.5，U4） */
const isGongzhu = computed(() => props.family === 'gongzhu')

/**
 * 贡牌/还贡只在贡牌阶段（服务端 `tribute.open`）显示；阶段结束后不再常驻牌桌，
 * 也不再给此后打出的牌挂「贡」「还」角标（仍由系统播报告知谁贡/还了什么）。
 */
const tributeActive = computed(() => Boolean(props.tribute?.open))

/** 分牌归属：只读 `exposed.score_cards`（按收到者），不再铺累计出/收牌面 */
const scoreBySeat = computed(() => {
  const map = new Map<number, ExposedScoreCard[]>()
  for (const item of view.value.score_cards || []) {
    const seat = Number(item.seat)
    if (!map.has(seat)) map.set(seat, [])
    map.get(seat)?.push(item)
  }
  return map
})

/** 同一张牌在最后出牌行里也能带分牌角标（title 写明收到者） */
const scoreByCard = computed(() => {
  const map = new Map<string, ExposedScoreCard>()
  for (const item of view.value.score_cards || []) {
    map.set(String(item.card), item)
  }
  return map
})

/**
 * 贡牌 / 还贡按「收到者」归位（掼蛋：换手不是打出）；角标按来源清单取「贡」「还」。
 * 只在贡牌阶段非空，阶段结束后专属行与角标一起消失。
 */
const tributeBySeat = computed(() => {
  const map = new Map<number, Map<string, string>>()
  if (!tributeActive.value) return map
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
  const score = scoreByCard.value.get(card)
  if (score) {
    const points = Number(score.points || 0)
    const owner = Number(score.seat)
    badges.push({
      variant: 'score',
      text: scoreText(score),
      sign: points > 0 ? 'plus' : points < 0 ? 'minus' : 'none',
      title: `${score.kind === 'transformer' ? '变压器：倍数牌' : `${score.label}：基础分 ${points}`}（收到者：${nameOf(owner)}）`
    })
  }
  if (bright.has(card)) {
    badges.push({ variant: 'bright', text: '亮', title: '明亮：亮出牌面' })
  }
  const gift = tributeBySeat.value.get(seat)?.get(card)
  if (gift) {
    badges.push({ variant: 'bright', text: gift, title: gift === '贡' ? '进贡到手' : '还贡到手' })
  }
  if (props.dealerSeat === seat && bottomSet.value.has(card)) {
    badges.push({ variant: 'trump', text: '底', title: '底牌（结算公开）' })
  }
  return badges
}

function nameOf(seat: number): string {
  const seatView = props.seats[seat]
  if (!seatView || !seatView.occupied) return `座位${seat + 1}`
  return seatView.display_name || `座位${seat + 1}`
}

const compact = computed(() => props.layout === 'compact')

/** 当前墩有出牌或过动作 → 当前墩；否则 → 最近一墩（事件优先，快照兜底） */
const activeTrick = computed<TrickView | null>(() => {
  const current = props.trick
  if (current && ((current.plays?.length || 0) > 0 || (current.passed?.length || 0) > 0)) {
    return current
  }
  return props.lastTrick || null
})

/** 专属行/底牌等直出 CardFace 的小牌同样按角标模式（≥56px 才用整张牌面） */
const cornerCards = computed(() => props.cardWidth < 56)

const zones = computed<Zone[]>(() => {
  const base = props.lookSeat === null || props.lookSeat === undefined ? 0 : props.lookSeat
  const order = [
    { key: 'self', area: 'exposed-self', seat: base },
    { key: 'right', area: 'exposed-right', seat: (base + 1) % 4 },
    { key: 'top', area: 'exposed-top', seat: (base + 2) % 4 },
    { key: 'left', area: 'exposed-left', seat: (base + 3) % 4 }
  ]
  const trick = activeTrick.value
  const plays = trick?.plays || []
  const passedSeats = new Set((trick?.passed || []).map((seat) => Number(seat)))
  const relaySeat =
    typeof props.trick?.relay_seat === 'number' && !((props.trick?.plays?.length || 0) > 0)
      ? Number(props.trick?.relay_seat)
      : null
  const lastPlay = plays.length ? plays[plays.length - 1] : null
  const lastCard = lastPlay?.cards?.length ? lastPlay.cards[lastPlay.cards.length - 1] : null

  return order.map((slot) => {
    const seatView = props.seats[slot.seat]
    const name = nameOf(slot.seat)
    const occupied = Boolean(seatView?.occupied)
    const bright = new Set(seatView?.bright_cards || [])
    const passed = passedSeats.has(slot.seat)

    // 每席只显示本轮最后一次动作：已过则只给「过」，不显示更早出牌
    let cards: string[] = []
    if (!passed) {
      for (let index = plays.length - 1; index >= 0; index -= 1) {
        if (Number(plays[index].seat) === slot.seat) {
          cards = [...(plays[index].cards || [])]
          break
        }
      }
    }

    // 拱猪已收分牌按收到者单列（自家进「我的收获」行，不与本轮出牌混排）
    const scoreItems = isGongzhu.value
      ? (scoreBySeat.value.get(slot.seat) || []).filter((item) =>
          ['pig', 'sheep', 'transformer', 'heart'].includes(String(item.kind))
        )
      : []
    const scoreCards = new Set(scoreItems.map((item) => String(item.card)))

    // 专属行：明亮牌 / 贡牌还贡 / 底牌；已收分牌走上面的 scoreItems 独立行
    const extras: string[] = []
    const pushExtra = (card: string | null | undefined) => {
      if (!card) return
      const value = String(card)
      if (scoreCards.has(value)) return
      if (!extras.includes(value)) extras.push(value)
    }
    for (const card of seatView?.bright_cards || []) pushExtra(card)
    for (const [card] of tributeBySeat.value.get(slot.seat) || []) pushExtra(card)
    if (props.dealerSeat === slot.seat) {
      for (const card of props.bottomCards || []) pushExtra(card)
    }

    return {
      key: slot.key,
      area: slot.area,
      seat: slot.seat,
      name,
      occupied,
      isTurn: props.turn === slot.seat,
      relay: relaySeat !== null && relaySeat === slot.seat,
      dimCount: seatView?.reveal?.dim || 0,
      passed,
      playCards: cards.map((card) => ({
        card,
        badges: badgesOf(slot.seat, card, bright),
        prominent: scoreByCard.value.has(card),
        highlight: card === lastCard && lastPlay?.seat === slot.seat
      })),
      scoreItems,
      brightCards: seatView?.bright_cards || [],
      extras: extras.map((card) => ({
        card,
        badges: badgesOf(slot.seat, card, bright),
        prominent: scoreByCard.value.has(card),
        highlight: false
      }))
    }
  })
})

const remainingCards = computed(() =>
  props.seats.reduce((total, seat) => total + (seat.occupied ? seat.hand_count : 0), 0)
)
const trickNo = computed(
  () => props.trick?.trick_no ?? props.lastTrick?.trick_no ?? 0
)
const revealText = computed(() => {
  if (!props.reveal || !props.reveal.open) return ''
  return `已亮 ${props.reveal.revealed_total} 张`
})
const roleOf = (zone: Zone): string =>
  zone.key === 'self' ? '自己' : zone.key === 'top' ? '对家' : zone.key === 'left' ? '左家' : '右家'

const COMPACT_ORDER = ['self', 'left', 'top', 'right'] as const

interface CompactScoreGroup {
  key: string
  label: string
  ownerName: string
  items: ExposedScoreCard[]
  brightCards: string[]
  harvest: boolean
}

interface CompactExtraGroup {
  key: string
  label: string
  items: ZoneCard[]
}

/** compact 专属行里的分牌组：自家「我的收获」在前，他家按收到者分组（不横滚） */
const compactScoreGroups = computed<CompactScoreGroup[]>(() => {
  if (!isGongzhu.value) return []
  return COMPACT_ORDER.flatMap((key) => {
    const zone = zones.value.find((item) => item.key === key)
    if (!zone || !zone.scoreItems.length) return []
    return [
      {
        key: `score-${zone.key}-${zone.seat}`,
        label: zone.key === 'self' ? '我的收获' : `${roleOf(zone)} ${zone.name}`,
        ownerName: zone.name,
        items: zone.scoreItems,
        brightCards: zone.brightCards,
        harvest: zone.key === 'self'
      }
    ]
  })
})

/** compact 专属行里的明亮牌 / 贡牌 / 底牌（不混入最后一轮） */
const compactExtraGroups = computed<CompactExtraGroup[]>(() =>
  COMPACT_ORDER.flatMap((key) => {
    const zone = zones.value.find((item) => item.key === key)
    if (!zone || !zone.extras.length) return []
    return [
      {
        key: `extra-${zone.key}-${zone.seat}`,
        label: `${roleOf(zone)} ${zone.name}`,
        items: zone.extras
      }
    ]
  })
)

const hasCompactGroups = computed(
  () => compactScoreGroups.value.length > 0 || compactExtraGroups.value.length > 0
)
</script>

<template>
  <div
    class="exposed-zone"
    :class="[compact ? 'exposed-zone-compact' : '', isGongzhu ? 'exposed-zone-gongzhu' : '']"
  >
    <div class="exposed-line">
      <div
        v-for="zone in zones"
        :key="zone.key"
        class="exposed-slot"
        :class="[zone.area, zone.occupied ? '' : 'exposed-slot-empty', zone.isTurn ? 'exposed-slot-turn' : '']"
      >
        <p class="exposed-label" :title="`${roleOf(zone)} · ${zone.name}`">
          <span class="truncate">{{ zone.name }}</span>
          <span v-if="zone.relay" class="exposed-counts exposed-relay">· 接风</span>
          <span v-if="zone.passed" class="exposed-counts">· 过</span>
          <span v-else-if="zone.playCards.length" class="exposed-counts">
            · 本轮出 {{ zone.playCards.length }} 张
          </span>
          <span v-if="zone.dimCount > 0" class="text-amber-400/90" title="暗亮：只报张数，不出牌面">
            暗 ×{{ zone.dimCount }}
          </span>
        </p>

        <!-- 掼蛋「过」：只显示标记，不显示其更早出牌（05 §4.5.5） -->
        <div v-if="zone.passed" class="exposed-cards">
          <span class="exposed-pass">过</span>
        </div>
        <ExposedCardRow
          v-else-if="zone.playCards.length"
          :items="zone.playCards"
          :card-width="cardWidth"
          :stack="compact"
          :min-step="compact ? 8 : 0"
        />

        <template v-if="!compact">
          <!-- 拱猪自家「我的收获」：独立于上行本轮出牌，只显示已收分牌（05 §4.5.5，U4） -->
          <ScoreCardRow
            v-if="zone.key === 'self' && zone.scoreItems.length"
            :items="zone.scoreItems"
            :card-width="cardWidth"
            label="我的收获"
            :owner-name="zone.name"
            :bright-cards="zone.brightCards"
            :min-step="14"
            stacked
            harvest
          />

          <div v-if="zone.extras.length" class="exposed-extras">
            <div
              v-for="item in zone.extras"
              :key="`${zone.seat}-extra-${item.card}`"
              class="relative"
              :class="item.prominent ? 'exposed-card-score' : ''"
            >
              <CardFace
                :card-key="item.card"
                :width="cardWidth"
                :width-class="cardWidth > 0 ? '' : 'w-[34px] md:w-[40px]'"
                :corner="cornerCards"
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

          <!-- 他家已收分牌：仍按收到者显示在各自方位，专属行独立于本轮出牌（05 §4.5.5） -->
          <ScoreCardRow
            v-if="zone.key !== 'self' && zone.scoreItems.length"
            :items="zone.scoreItems"
            :card-width="cardWidth"
            :owner-name="zone.name"
            :bright-cards="zone.brightCards"
            :min-step="14"
            stacked
          />
        </template>
      </div>

      <div class="exposed-center">
        <span class="exposed-center-value">{{ remainingCards }}</span>
        <span class="exposed-center-label">
          {{ revealText || `第 ${trickNo || '—'} 墩` }}
        </span>
      </div>
    </div>

    <!-- 手机 compact 专属行：拱猪收获/他家分牌 + 明亮/贡牌/底牌，独立于最后一轮 -->
    <div v-if="compact && hasCompactGroups" class="exposed-compact-strip">
      <ScoreCardRow
        v-for="group in compactScoreGroups"
        :key="group.key"
        :items="group.items"
        :card-width="cardWidth"
        :label="group.label"
        :owner-name="group.ownerName"
        :bright-cards="group.brightCards"
        :harvest="group.harvest"
        :min-step="14"
        stacked
      />
      <div v-for="group in compactExtraGroups" :key="group.key" class="exposed-compact-extras">
        <span class="score-row-label">{{ group.label }}</span>
        <ExposedCardRow
          :items="group.items"
          :card-width="cardWidth"
          row-class="exposed-extras"
          stack
          :min-step="10"
        />
      </div>
    </div>
  </div>
</template>
