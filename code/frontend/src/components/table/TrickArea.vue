<script setup lang="ts">
import { computed } from 'vue'

import CardFace from '../CardFace.vue'
import type { RevealView, SeatView, TrickView } from '../../types'

/**
 * 牌河 / 出牌区（05 §4.5.1）。
 *
 * - 一墩一圈：当前墩是一圈四个方位，上一墩保留一圈（本地由事件拼，重连不补播）；
 * - 最后一家出的牌叠在上层并带 `ring-1 ring-gold-300`，不用文字堆叠；
 * - 座位方位以「视角座位」为锚：自己在下方，下家（seat+1）在右，对家在上，上家在左。
 */
const props = withDefaults(
  defineProps<{
    trick: TrickView | null
    lastTrick?: TrickView | null
    seats: SeatView[]
    lookSeat?: number | null
    turn?: number | null
    phase?: string
    status?: string
    reveal?: RevealView | null
    lastTrickWinner?: number | null
  }>(),
  {
    lastTrick: null,
    lookSeat: null,
    turn: null,
    phase: '',
    status: 'waiting',
    reveal: null,
    lastTrickWinner: null
  }
)

const anchor = computed(() => (props.lookSeat === null ? 0 : props.lookSeat))
/**
 * 方位类名必须写成静态字面量：`@layer components` 里的 `.trick-slot-*` 会被 Tailwind
 * 按「源码里出现过」保留，模板字符串拼出来的类名会被摇树掉，四席就退化成自动排列。
 */
const SLOT_CLASS: Record<string, string> = {
  bottom: 'trick-slot-bottom',
  right: 'trick-slot-right',
  top: 'trick-slot-top',
  left: 'trick-slot-left'
}
const slots = computed(() => {
  const base = anchor.value
  return [
    { key: 'bottom', seat: base },
    { key: 'right', seat: (base + 1) % 4 },
    { key: 'top', seat: (base + 2) % 4 },
    { key: 'left', seat: (base + 3) % 4 }
  ]
})

const plays = computed(() => props.trick?.plays || [])
const lastPlaySeat = computed(() =>
  plays.value.length ? plays.value[plays.value.length - 1].seat : null
)

function playOf(seat: number): string[] {
  const item = plays.value.find((play) => play.seat === seat)
  return item?.cards || []
}

function seatName(seat: number | null | undefined): string {
  if (seat === null || seat === undefined) return '牌桌'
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
    return plays.value.length ? '本墩进行中' : `${seatName(props.turn)} 首引`
  }
  return '等待开局'
})

const winnerName = computed(() => {
  if (props.lastTrickWinner !== null && props.lastTrickWinner !== undefined) {
    return seatName(props.lastTrickWinner)
  }
  if (props.lastTrick?.lead_seat !== null && props.lastTrick?.lead_seat !== undefined) {
    return seatName(props.lastTrick.lead_seat)
  }
  return ''
})

const lastTrickCards = computed(() => {
  const playsList = props.lastTrick?.plays || []
  return playsList.reduce((total, item) => total + item.cards.length, 0)
})
</script>

<template>
  <div class="trick-area">
    <div class="trick-head">
      <span class="trick-no">第 {{ trick?.trick_no ?? 0 }} 墩</span>
      <span class="trick-phase">{{ headText }}</span>
    </div>

    <!-- 上一墩：保留一圈，避免「一墩一圈」被冲掉 -->
    <div v-if="lastTrick && lastTrick.plays.length" class="last-trick">
      <span class="text-[10px] tracking-[0.14em] text-ink-300/50">上一墩</span>
      <span class="text-[11px] text-gold-300">{{ winnerName }} 收</span>
      <span class="text-[10px] text-ink-300/55">{{ lastTrickCards }} 张</span>
      <div class="last-trick-cards hidden items-end gap-2 sm:flex">
        <div v-for="item in lastTrick.plays" :key="`last-${item.seat}`" class="flex items-end gap-[1px]">
          <CardFace
            v-for="card in item.cards"
            :key="`${item.seat}-${card}`"
            :card-key="card"
            width-class="w-[20px]"
            dim
          />
        </div>
      </div>
    </div>

    <div class="trick-ring">
      <div
        v-for="slot in slots"
        :key="slot.key"
        class="trick-slot"
        :class="[SLOT_CLASS[slot.key], playOf(slot.seat).length ? 'trick-slot-filled' : '']"
      >
        <span class="trick-seat-name">{{ seatName(slot.seat) }}</span>
        <div v-if="playOf(slot.seat).length" class="flex items-end gap-[2px]">
          <CardFace
            v-for="card in playOf(slot.seat)"
            :key="card"
            :card-key="card"
            width-class="w-[38px] sm:w-[52px]"
            :highlight="slot.seat === lastPlaySeat"
          />
        </div>
        <span v-else class="trick-empty-slot" aria-hidden="true" />
      </div>

      <div class="trick-center">
        <span v-if="phase === 'reveal' && reveal" class="trick-center-text">
          已亮 {{ reveal.revealed_total }} 张
        </span>
        <span v-else-if="!plays.length" class="trick-center-text">{{ headText }}</span>
        <span v-else class="trick-center-text">{{ plays.length }}/4 家已出</span>
      </div>
    </div>
  </div>
</template>
