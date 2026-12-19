<script setup lang="ts">
import { computed } from 'vue'

import CardFace from '../CardFace.vue'
import CardBadge from '../table/CardBadge.vue'
import { cardInfo, rankOf } from '../../utils/cards'
import type { ReplayEvent } from '../../types'

/**
 * 事件回放（05 §4.6）。
 *
 * **只读**：这里没有任何按钮、没有 `legal`、不发 WS 动作——`seq` 顺序即播放顺序。
 * 牌面走 S9 的 `CardFace`，角标走 `CardBadge`（主牌/级牌、逢人配），与牌桌同一套视觉。
 * 事件日志只带 `{seq, seat, action, cards, ts}`，因此播报文案按 `action` 固定映射，
 * 不猜规则、不补牌张。
 */
const props = withDefaults(
  defineProps<{
    events: ReplayEvent[]
    /** 玩法族编码：`guandan` 才渲染「逢人配」角标 */
    familyCode?: string
    /** 本局级牌点数（0 = 不适用） */
    levelNo?: number
    /** 主花色（null = 无主或不适用） */
    trumpSuit?: string | null
    /** 座位 → 昵称（服务端座位快照） */
    seatNames?: Record<number, string>
    loading?: boolean
  }>(),
  { familyCode: '', levelNo: 0, trumpSuit: null, seatNames: () => ({}), loading: false }
)

interface ReplayRow {
  seq: number
  seat: number | null
  name: string
  label: string
  cards: string[]
  /** minor = 阶段/轮转这类结构性事件，弱化展示 */
  minor: boolean
  time: string
}

const ACTION_LABELS: Record<string, string> = {
  deal: '发牌',
  phase: '阶段切换',
  turn: '轮转',
  bid_open: '开始亮主',
  flip_trump: '定主',
  bury_bottom: '扣底',
  bottom_reveal: '抠底公开',
  dealer: '庄家轮换',
  play: '出牌',
  pass: '过',
  trick_settle: '一墩收口',
  round_settle: '本局结算',
  reveal_open: '亮牌开始',
  reveal: '亮牌',
  reveal_forced: '逼亮',
  reveal_closed: '亮牌结束',
  tribute_open: '开始进贡',
  tribute: '进贡',
  return_tribute: '还贡',
  tribute_resist: '抗贡',
  ace_result: '打 A 结果'
}

const MINOR_ACTIONS = new Set(['phase', 'turn', 'deal'])

const sortedEvents = computed(() =>
  [...(props.events || [])].sort((left, right) => (left.seq ?? 0) - (right.seq ?? 0))
)

function seatName(seat: number | null): string {
  if (seat === null || seat === undefined) return '全场'
  return props.seatNames[seat] || `座位 ${seat + 1}`
}

function timeOf(ts: number): string {
  if (!ts) return ''
  const date = new Date(ts * 1000)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

const rows = computed<ReplayRow[]>(() =>
  sortedEvents.value.map((event) => ({
    seq: event.seq,
    seat: event.seat,
    name: seatName(event.seat),
    label: ACTION_LABELS[event.action] || (event.action ? event.action : '事件'),
    cards: Array.isArray(event.cards) ? event.cards : [],
    minor: MINOR_ACTIONS.has(event.action) && !(event.cards || []).length,
    time: timeOf(event.ts)
  }))
)

/** 主牌 / 级牌角标（05 §4.5.2）：与牌桌同一口径，只按本局级牌与主花色判定 */
function cardBadge(cardKey: string): { text: string; variant: 'trump' | 'wild' } | null {
  const info = cardInfo(cardKey)
  if (!info.suit) return null
  if (props.familyCode === 'guandan' && info.suit === 'H' && props.levelNo > 0
    && rankOf(cardKey) === props.levelNo) {
    return { text: '配', variant: 'wild' }
  }
  if (props.trumpSuit && info.suit === props.trumpSuit) return { text: '主', variant: 'trump' }
  if (props.levelNo > 0 && rankOf(cardKey) === props.levelNo) {
    return { text: '级', variant: 'trump' }
  }
  return null
}
</script>

<template>
  <div class="rounded-xl border border-cream-100/10 bg-felt-950/40">
    <div class="flex items-center justify-between border-b border-cream-100/10 px-3 py-2">
      <p class="text-[10px] tracking-[0.24em] text-gold-400/70">回放 · 只读</p>
      <span class="text-[11px] text-ink-300/60">{{ rows.length }} 条事件</span>
    </div>

    <p v-if="loading" class="px-3 py-6 text-center text-[12px] text-ink-300/60">读取事件日志…</p>
    <p v-else-if="!rows.length" class="px-3 py-6 text-center text-[12px] text-ink-300/60">
      这一局没有可回放的事件日志
    </p>

    <ol v-else class="max-h-[52vh] space-y-1 overflow-y-auto px-2 py-2">
      <li
        v-for="row in rows"
        :key="row.seq"
        class="rounded-lg px-2 py-1.5"
        :class="row.minor ? 'text-ink-300/55' : 'bg-cream-100/[0.03] text-cream-100'"
      >
        <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] leading-snug">
          <span class="font-num text-[10px] text-gold-400/60">#{{ row.seq }}</span>
          <span v-if="!row.minor" class="font-medium text-cream-100">{{ row.name }}</span>
          <span :class="row.minor ? '' : 'text-gold-300'">{{ row.label }}</span>
          <span v-if="row.minor" class="text-[11px] text-ink-300/45">{{ row.name }}</span>
          <span v-if="row.time" class="ml-auto font-num text-[10px] text-ink-300/40">{{ row.time }}</span>
        </div>

        <div v-if="row.cards.length" class="mt-1.5 flex flex-wrap gap-x-2.5 gap-y-2">
          <div v-for="card in row.cards" :key="`${row.seq}-${card}`" class="relative">
            <CardFace
              :card-key="card"
              width-class="w-11 sm:w-12"
              corner
              :gold="Boolean(cardBadge(card))"
            >
              <CardBadge
                v-if="cardBadge(card)"
                :variant="cardBadge(card)?.variant || 'trump'"
                :text="cardBadge(card)?.text || ''"
                class="absolute right-0 top-0 translate-x-1/3 -translate-y-1/2"
              />
            </CardFace>
          </div>
        </div>
      </li>
    </ol>
  </div>
</template>
