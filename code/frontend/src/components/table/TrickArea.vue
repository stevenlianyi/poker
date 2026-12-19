<script setup lang="ts">
import { computed } from 'vue'

import type { RevealView, SeatView, TrickView } from '../../types'

/**
 * 内层上缘文字条（05 §4.5.1 / §4.5.5）。
 *
 * 只承担两句文字：本墩进度 + 「上一墩 X 收 N 张」；**牌面统一交给摊牌区**
 * （`ExposedZone`）渲染，避免同一墩在牌河与摊牌区各画一遍。
 * 「X」一律取本墩赢家 `winner_seat`，不再回退首引者（改正 #1）。
 */
const props = withDefaults(
  defineProps<{
    trick: TrickView | null
    lastTrick?: TrickView | null
    seats: SeatView[]
    turn?: number | null
    phase?: string
    status?: string
    reveal?: RevealView | null
    lastTrickWinner?: number | null
    /** 掼蛋接风领出座位（新一墩首手尚未打出时有效） */
    relaySeat?: number | null
  }>(),
  {
    lastTrick: null,
    turn: null,
    phase: '',
    status: 'waiting',
    reveal: null,
    lastTrickWinner: null,
    relaySeat: null
  }
)

const plays = computed(() => props.trick?.plays || [])

function seatName(seat: number | null | undefined): string {
  if (seat === null || seat === undefined) return ''
  return props.seats[seat]?.display_name || `座位${seat + 1}`
}

const headText = computed(() => {
  if (props.status === 'waiting') return '等待开局'
  if (props.status === 'settled') return '本局已结算'
  if (props.status === 'finished' || props.status === 'closed') return '本场已结束'
  if (props.phase === 'reveal') {
    const pending = props.reveal?.pending_seats?.length || 0
    return pending > 0 ? `亮牌阶段 · 还有 ${pending} 家未亮` : '亮牌阶段'
  }
  if (props.phase === 'tribute') return '贡牌阶段'
  if (props.phase === 'play') {
    if (plays.value.length) return '本墩进行中'
    if (props.relaySeat !== null && props.relaySeat !== undefined) {
      return `${seatName(props.relaySeat)} 接风领出`
    }
    return `${seatName(props.turn)} 首引`
  }
  return '等待开局'
})

/**
 * 已结算的那一墩：优先 store 记下的 `lastTrick`（`event.trick_settled`）；
 * 刷新页面时没有事件，退回快照里 `winner_seat` 已落地、牌还在的 `trick`。
 */
const settledTrick = computed<TrickView | null>(() => {
  if (props.lastTrick && props.lastTrick.plays.length) return props.lastTrick
  const current = props.trick
  if (!current) return null
  const winner = current.winner_seat
  if (winner === null || winner === undefined) return null
  return current.plays.length ? current : null
})

/** 本墩赢家：服务端 `winner_seat` 优先，其次 store 记下的同值字段；绝不回退首引 */
const winnerSeat = computed(() => {
  if (props.lastTrickWinner !== null && props.lastTrickWinner !== undefined) {
    return props.lastTrickWinner
  }
  const value = settledTrick.value?.winner_seat
  return value === undefined || value === null ? null : Number(value)
})

const winnerName = computed(() => seatName(winnerSeat.value) || '—')

const lastTrickCards = computed(() =>
  (settledTrick.value?.plays || []).reduce((total, item) => total + item.cards.length, 0)
)
</script>

<template>
  <div class="trick-bar">
    <span class="trick-no">第 {{ trick?.trick_no ?? 0 }} 墩</span>
    <span class="trick-phase" :class="relaySeat != null ? 'trick-phase-relay' : ''">{{ headText }}</span>
    <span v-if="settledTrick" class="trick-last">
      上一墩
      <span class="trick-last-winner">{{ winnerName }}</span>
      收 {{ lastTrickCards }} 张
    </span>
  </div>
</template>
