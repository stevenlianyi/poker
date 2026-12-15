<script setup lang="ts">
import { computed } from 'vue'

import type { BidEntry, BidView, SeatView, TrumpDeclarationView } from '../../types'

/**
 * 升级(双扣)亮主竞拍信息面板（05 §4.5.2 / §4.5.3，U8）。
 *
 * 四家同时竞拍：只展示服务端 `bid` / `bid_submitted` / `trump_declared` 的字段，
 * 不显示单座位「轮到你亮主」，不本地计算权重、花色、时间戳或庄家。
 * 桌面与手机共用同一组件；手机传 `compact` 只压缩排布，不删信息。
 */
const props = withDefaults(
  defineProps<{
    bid?: BidView | null
    /** 已提交座位（含本人乐观提交态，仍来自服务端提交结果） */
    submittedSeats?: number[]
    /** 待提交座位 */
    pendingSeats?: number[]
    /** 服务端共享 deadline 剩余秒数；限时关闭时为 null（不渲染倒计时） */
    deadlineSeconds?: number | null
    seats?: SeatView[]
    /** 最终定主（`event.trump_declared` 一次给出；仅扣底阶段展示） */
    final?: TrumpDeclarationView | null
    compact?: boolean
  }>(),
  {
    bid: null,
    submittedSeats: () => [],
    pendingSeats: () => [],
    deadlineSeconds: null,
    seats: () => [],
    final: null,
    compact: false
  }
)

const seatList = computed<number[]>(() => {
  const seats = props.bid?.seats || []
  return seats.length ? seats : [0, 1, 2, 3]
})
const submittedSet = computed(() => new Set(props.submittedSeats || []))
const total = computed(() => seatList.value.length || 4)
const submittedCount = computed(() => props.submittedSeats?.length || 0)
const publicBids = computed<BidEntry[]>(() => props.bid?.bids || [])

function seatName(seat: number): string {
  return props.seats[seat]?.display_name || `座位${seat + 1}`
}

function entryLabel(entry: BidEntry): string {
  if (entry.label) return entry.label
  return entry.mode === 'skip' ? '不亮主' : '已提交'
}
</script>

<template>
  <div
    v-if="bid && bid.open"
    class="bid-panel"
    :class="compact ? 'bid-panel-compact' : ''"
    role="status"
    aria-live="polite"
    aria-label="亮主竞拍"
  >
    <div class="bid-head">
      <span class="bid-title">亮主中 · 已提交 {{ submittedCount }}/{{ total }}</span>
      <span v-if="deadlineSeconds !== null" class="bid-deadline">
        倒计时 {{ deadlineSeconds }}s
      </span>
    </div>

    <div class="bid-seats">
      <span
        v-for="seat in seatList"
        :key="`bid-seat-${seat}`"
        class="bid-seat"
        :class="submittedSet.has(seat) ? 'bid-seat-done' : 'bid-seat-pending'"
      >
        {{ seatName(seat) }} · {{ submittedSet.has(seat) ? '已提交' : '待提交' }}
      </span>
    </div>

    <div v-if="publicBids.length" class="bid-public">
      <span v-for="entry in publicBids" :key="`bid-entry-${entry.seat}`" class="bid-entry">
        <span class="bid-entry-seat">{{ seatName(entry.seat) }}</span>
        <span class="bid-entry-label">{{ entryLabel(entry) }}</span>
      </span>
    </div>
    <p v-else class="bid-empty">尚未有公开提交</p>
  </div>

  <div v-else-if="final" class="bid-final" role="status">
    <span class="bid-final-title">最终定主</span>
    <span class="bid-final-value">
      {{ final.seat === null ? final.label : `${seatName(final.seat)} ${final.label}` }}
    </span>
  </div>
</template>
