<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, Home, ListOrdered } from 'lucide-vue-next'

import ModalShell from '../common/ModalShell.vue'
import CardFace from '../CardFace.vue'
import type { MatchView, RoundResult, SeatView } from '../../types'
import { cardInfo } from '../../utils/cards'

/**
 * 本局结算（05 §4.5.3）。
 *
 * 展示服务端 `event.round_settled` 的 `score_delta` / `detail`：
 * 本局得分、累计分、名次、拱猪明暗亮贡献（明亮给牌面、暗亮只给张数）；
 * 不做任何得分推算。`match_over` 时隐藏「下一局」。
 */
interface SeatDetail {
  pig?: number
  sheep?: number
  heart?: number
  mt?: number
  score?: number
  slam?: boolean
  all_red?: boolean
  blank_squeeze?: boolean
  pig_count?: number
  sheep_count?: number
  heart_count?: number
  transformer_count?: number
  /** 分牌的具体牌面与归属（`gongzhu/score.py` 的 `score_cards`，05 §4.5.5） */
  score_cards?: ScoreCardItem[]
}

interface ScoreCardItem {
  card: string
  kind: string
  label: string
  points: number
}

const props = withDefaults(
  defineProps<{
    open: boolean
    result: RoundResult | null
    match?: MatchView | null
    seats: SeatView[]
    familyName?: string
    /** 玩法族代码：升级(双扣) 的抠底/级别口径按它切换（05 §4.5.2） */
    familyCode?: string
    isHost?: boolean
    aborted?: boolean
  }>(),
  {
    match: null,
    familyName: '',
    familyCode: '',
    isHost: false,
    aborted: false
  }
)

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'next'): void
  (event: 'lobby'): void
}>()

const showTotals = ref(false)

const seatDetails = computed<SeatDetail[]>(() => {
  const detail = (props.result?.detail || {}) as Record<string, unknown>
  return Array.isArray(detail.seats) ? (detail.seats as SeatDetail[]) : []
})

const revealDetail = computed<Record<string, { bright?: string[]; dim?: number }>>(() => {
  const detail = (props.result?.detail || {}) as Record<string, unknown>
  const value = detail.reveal
  return value && typeof value === 'object' ? (value as Record<string, { bright?: string[]; dim?: number }>) : {}
})

const rows = computed(() =>
  props.seats.map((seat, index) => {
    const delta = props.result?.score_delta?.[index] ?? 0
    const total = props.match?.totals?.[index] ?? seat.total_score ?? 0
    const rank = props.match?.ranking?.find((item) => item.seat === index)?.rank ?? null
    const reveal = revealDetail.value[String(index)] || {}
    const detail = seatDetails.value[index] || {}
    return {
      seat: index,
      name: seat.display_name || `座位${index + 1}`,
      delta,
      total,
      rank,
      bright: reveal.bright?.length || 0,
      dim: reveal.dim || 0,
      detail,
      isWinner: props.result?.winner_seat === index
    }
  })
)

const matchOver = computed(() => Boolean(props.result?.match_over))
const isShuangkou = computed(() => props.familyCode === 'shuangkou')
const isGuandan = computed(() => props.familyCode === 'guandan')
const isGongzhu = computed(() => props.familyCode === 'gongzhu')
/** 按级别结算的玩法族（升级/掼蛋）：总账显示「打 x」而不是累计分 */
const isLevelFamily = computed(() => isShuangkou.value || isGuandan.value)
/** 掼蛋本局摘要：只读 `detail`（级牌、升级数、上下游、过 A） */
const guandanDetail = computed(() => {
  const detail = (props.result?.detail || {}) as Record<string, unknown>
  const ace = (detail.ace || {}) as Record<string, unknown>
  const ranks = Array.isArray(detail.ranks) ? (detail.ranks as number[]) : []
  const levels = Array.isArray(detail.levels) ? (detail.levels as number[]) : []
  return {
    level: Number(detail.level_no || 0),
    promote: Number(detail.promote || 0),
    ranks,
    partnerRank: Number(detail.partner_rank || 0),
    levels,
    acePassed: Boolean(ace.passed),
    aceFailCount: Number(ace.ace_fail_count || 0),
    aceReset: Boolean(ace.reset),
    orderText: ranks
      .map((seat, index) => {
        const name = props.seats[seat]?.display_name || `座位${seat + 1}`
        const label = ['上游', '二游', '三游', '下游'][index] || `${index + 1} 游`
        return `${label} ${name}`
      })
      .join(' · ')
  }
})
/** 升级(双扣) 本局摘要：只读 `detail`（抠底、合计、升级数、下一局庄家） */
const shuangkouDetail = computed(() => {
  const detail = (props.result?.detail || {}) as Record<string, unknown>
  const squeeze = (detail.squeeze || {}) as Record<string, unknown>
  return {
    level: Number(detail.level_no || 0),
    noTrump: Boolean(detail.no_trump),
    defenderPoints: Number(detail.defender_points || 0),
    squeezeTriggered: Boolean(squeeze.triggered),
    squeezeScore: Number(squeeze.score || 0),
    squeezeCount: Number(squeeze.count || 0),
    squeezeMultiplier: Number(squeeze.multiplier || Number(squeeze.count || 0) * 2),
    bottomScore: Number(squeeze.bottom_score || 0),
    total: Number(detail.total || 0),
    promote: Number(detail.promote || 0),
    side: String(detail.side || ''),
    nextDealer: detail.next_dealer_seat === undefined ? null : Number(detail.next_dealer_seat),
    bottomCount: Number((detail.bottom as Record<string, unknown> | undefined)?.count || 0)
  }
})
const ranked = computed(() =>
  [...rows.value].sort((left, right) => {
    const leftRank = left.rank ?? 99
    const rightRank = right.rank ?? 99
    return leftRank - rightRank
  })
)

function signed(value: number): string {
  return `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value)}`
}

/** 级牌数值 → 牌面文案（11–14 记作 J/Q/K/A） */
function levelText(value: number | null | undefined): string {
  if (!value) return '—'
  const table: Record<number, string> = { 11: 'J', 12: 'Q', 13: 'K', 14: 'A' }
  return table[value] || String(value)
}

function tone(value: number): string {
  if (value > 0) return 'text-jade-400'
  if (value < 0) return 'text-vermilion-400'
  return 'text-ink-300/80'
}

function breakdown(detail: SeatDetail): string {
  const parts: string[] = []
  if (detail.pig) parts.push(`猪 ${signed(detail.pig)}`)
  if (detail.sheep) parts.push(`羊 ${signed(detail.sheep)}`)
  if (detail.heart) parts.push(`红桃 ${signed(detail.heart)}`)
  if (detail.mt && detail.mt !== 1) parts.push(`变压器 ×${detail.mt}`)
  if (detail.slam) parts.push('满贯')
  if (detail.all_red) parts.push('满红')
  if (detail.blank_squeeze) parts.push('空压')
  return parts.join(' · ')
}

/** 明亮牌面：服务端给牌实例 ID，展示用中文牌名（改正 #6） */
function brightList(seat: number): string {
  const list = revealDetail.value[String(seat)]?.bright
  return Array.isArray(list) ? list.map((id) => cardInfo(String(id)).alt).join(' ') : ''
}

/** 分牌归属：结算按席位列出「谁收到了什么」（改正 #2，05 §4.5.5） */
function scoreCards(detail: SeatDetail | undefined): ScoreCardItem[] {
  const list = detail?.score_cards
  return Array.isArray(list) ? list : []
}

function scoreCardText(item: ScoreCardItem): string {
  if (item.kind === 'transformer') return '变压器'
  const points = Number(item.points || 0)
  const sign = points > 0 ? '+' : points < 0 ? '−' : ''
  if (item.kind === 'point') return `${sign}${Math.abs(points)}`
  return `${item.label} ${sign}${Math.abs(points)}`
}
</script>

<template>
  <ModalShell
    :open="open"
    :title="`${familyName || '本局'} · 第 ${result?.round_no ?? 0} 局结算`"
    :subtitle="aborted ? '本场提前结束：未结算的一局作废' : result?.summary || '服务端判定的本局结果'"
    max-width="max-w-xl"
    :close-on-backdrop="false"
    @close="emit('close')"
  >
    <div v-if="aborted" class="mb-3 rounded-xl border border-vermilion-500/40 bg-vermilion-500/10 px-3 py-2 text-[13px] text-vermilion-400">
      本场提前结束，已完成的局保留，未结算的这一局作废。
    </div>

    <!-- 升级(双扣)：抠底与升级摘要（服务端 detail，前端不推算） -->
    <div
      v-if="isShuangkou && !showTotals"
      class="mb-3 rounded-xl border border-gold-400/35 bg-gold-400/[0.06] px-3 py-2 text-[12px] text-ink-300/80"
    >
      <p class="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span>打 <span class="text-gold-300">{{ shuangkouDetail.level }}</span></span>
        <span>{{ shuangkouDetail.noTrump ? '无主' : '有主' }}</span>
        <span>闲家抓分 <span class="font-num text-cream-100">{{ shuangkouDetail.defenderPoints }}</span></span>
        <span>
          抠底
          <span class="font-num" :class="shuangkouDetail.squeezeTriggered ? 'text-vermilion-400' : 'text-ink-300/60'">
            {{ shuangkouDetail.squeezeTriggered ? shuangkouDetail.squeezeScore : 0 }}
          </span>
          <span v-if="shuangkouDetail.squeezeTriggered" class="text-ink-300/50">
            （底分 {{ shuangkouDetail.bottomScore }} × {{ shuangkouDetail.squeezeCount }} 张 × 2
            = {{ shuangkouDetail.squeezeMultiplier }} 倍）
          </span>
          <span v-else class="text-ink-300/50">（庄家保底）</span>
        </span>
        <span>合计 <span class="font-num text-cream-100">{{ shuangkouDetail.total }}</span></span>
      </p>
      <p class="mt-1">
        <span v-if="shuangkouDetail.side === 'dealer'" class="text-gold-300">
          庄家方升 {{ shuangkouDetail.promote }} 级
        </span>
        <span v-else class="text-jade-400">
          闲家上台<template v-if="shuangkouDetail.promote > 0">并升 {{ shuangkouDetail.promote }} 级</template>
        </span>
        <span v-if="shuangkouDetail.nextDealer !== null" class="ml-2 text-ink-300/55">
          下一局庄家：座位 {{ shuangkouDetail.nextDealer + 1 }}
        </span>
      </p>
    </div>

    <!-- 掼蛋：级牌与升级、上下游、过 A（服务端 detail，前端不推算） -->
    <div
      v-if="isGuandan && !showTotals"
      class="mb-3 rounded-xl border border-gold-400/35 bg-gold-400/[0.06] px-3 py-2 text-[12px] text-ink-300/80"
    >
      <p class="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span>打 <span class="text-gold-300">{{ levelText(guandanDetail.level) }}</span></span>
        <span>
          赢家升 <span class="font-num text-cream-100">{{ guandanDetail.promote }}</span> 级
        </span>
        <span v-if="guandanDetail.levels.length">
          两队级别
          <span class="font-num text-gold-300">
            {{ guandanDetail.levels.map((value) => levelText(value)).join(' / ') }}
          </span>
        </span>
        <span v-if="guandanDetail.partnerRank">
          队友第 <span class="font-num text-cream-100">{{ guandanDetail.partnerRank }}</span> 游
        </span>
      </p>
      <p v-if="guandanDetail.orderText" class="mt-1 text-ink-300/70">
        上下游：{{ guandanDetail.orderText }}
      </p>
      <p class="mt-1">
        <span v-if="guandanDetail.acePassed" class="text-jade-400">已过 A，本场结束</span>
        <span v-else-if="guandanDetail.aceFailCount > 0" class="text-vermilion-400">
          打 A 未过（本队第 {{ guandanDetail.aceFailCount }} 次）
        </span>
        <span v-else class="text-ink-300/55">继续打 A</span>
        <span v-if="guandanDetail.aceReset" class="ml-2 text-vermilion-400">
          三次未过，退回打 2
        </span>
      </p>
    </div>

    <div v-if="!showTotals" class="space-y-2">
      <div
        v-for="row in rows"
        :key="row.seat"
        class="rounded-xl border px-3 py-2"
        :class="row.isWinner ? 'border-gold-400/50 bg-gold-400/[0.07]' : 'border-cream-100/10 bg-cream-100/[0.03]'"
      >
        <div class="flex items-center gap-2">
          <span class="min-w-0 flex-1 truncate text-[13px] text-cream-100">
            {{ row.name }}
            <span v-if="row.isWinner" class="ml-1 text-[11px] text-gold-300">本局赢家</span>
          </span>
          <span class="font-num text-[15px]" :class="tone(row.delta)">{{ signed(row.delta) }}</span>
        </div>
        <div class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink-300/70">
          <span v-if="isLevelFamily">
            级别 <span class="text-gold-300">{{ levelText(row.total) }}</span>
          </span>
          <span v-else>累计 <span :class="tone(row.total)">{{ signed(row.total) }}</span></span>
          <span v-if="row.rank">名次 {{ row.rank }}</span>
          <template v-if="isGongzhu">
            <span>明 {{ row.bright }} / 暗 {{ row.dim }}</span>
          </template>
          <span v-if="breakdown(row.detail)" class="text-ink-300/55">{{ breakdown(row.detail) }}</span>
        </div>
        <p v-if="brightList(row.seat)" class="mt-1 truncate text-[10px] text-gold-400/70">
          明亮牌面：{{ brightList(row.seat) }}
        </p>
        <div v-if="scoreCards(row.detail).length" class="mt-1 flex flex-wrap items-center gap-1.5">
          <span class="text-[10px] text-ink-300/55">收到</span>
          <span
            v-for="item in scoreCards(row.detail)"
            :key="item.card"
            class="flex flex-col items-center gap-0.5"
            :title="`${row.name} 收到 ${cardInfo(item.card).alt}（${scoreCardText(item)}）`"
          >
            <CardFace :card-key="item.card" width-class="w-[22px]" corner dim />
            <span class="text-[9px] leading-none text-ink-300/70">{{ scoreCardText(item) }}</span>
          </span>
        </div>
      </div>
    </div>

    <!-- 总账：只读服务端 match.ranking / totals -->
    <div v-else class="space-y-2">
      <div class="flex items-center justify-between text-[11px] text-ink-300/60">
        <span>{{ isLevelFamily ? '级别总账（级别高者优）' : '累计总账（分高者优）' }}</span>
        <span v-if="match">
          打满 {{ match.round_limit > 0 ? `${match.round_no}/${match.round_limit}` : `${match.round_no} 局` }}
          <template v-if="match.target_score && !isLevelFamily"> · 目标 {{ match.target_score }}</template>
        </span>
      </div>
      <div
        v-for="row in ranked"
        :key="`total-${row.seat}`"
        class="flex items-center gap-3 rounded-xl border border-cream-100/10 bg-cream-100/[0.03] px-3 py-2"
      >
        <span class="flex h-6 w-6 items-center justify-center rounded-full bg-gold-400/15 font-num text-[11px] text-gold-300">
          {{ row.rank ?? '—' }}
        </span>
        <span class="min-w-0 flex-1 truncate text-[13px] text-cream-100">{{ row.name }}</span>
        <span v-if="isLevelFamily" class="font-num text-[15px] text-gold-300">
          打 {{ levelText(row.total) }}
        </span>
        <span v-else class="font-num text-[15px]" :class="tone(row.total)">{{ signed(row.total) }}</span>
      </div>
      <p v-if="match?.end_reason" class="text-[11px] text-ink-300/55">
        结束原因：{{
          match.end_reason === 'target_score'
            ? '累计分达标'
            : match.end_reason === 'round_limit'
              ? '打满局数'
              : match.end_reason === 'pass_ace'
                ? '过 A'
                : match.end_reason
        }}
      </p>
    </div>

    <template #footer>
      <div class="flex flex-wrap items-center justify-end gap-2 pb-3">
        <button type="button" class="btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px]" @click="showTotals = !showTotals">
          <ListOrdered class="h-3.5 w-3.5" />
          {{ showTotals ? '看本局' : '查看总账' }}
        </button>
        <button
          v-if="!matchOver"
          type="button"
          class="btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
          @click="emit('close')"
        >
          看牌桌
        </button>
        <button type="button" class="btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px]" @click="emit('lobby')">
          <Home class="h-3.5 w-3.5" />
          回大厅
        </button>
        <button
          v-if="!matchOver"
          type="button"
          class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold"
          :disabled="!isHost"
          :title="isHost ? '开下一局' : '只有房主可以开下一局'"
          @click="emit('next')"
        >
          下一局
          <ArrowRight class="h-4 w-4" />
        </button>
        <span v-else class="text-[12px] text-gold-300">本场结束，等待收桌</span>
      </div>
    </template>
  </ModalShell>
</template>
