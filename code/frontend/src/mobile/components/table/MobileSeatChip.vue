<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle2, Crown, Timer, UserRound, WifiOff } from 'lucide-vue-next'

import type { SeatView } from '../../../types'
import { finishedRankLabel } from '../../../utils/cards'

/**
 * 手机牌桌的座位小条（05 §4.9）。
 *
 * - `layout="bar"`：对家横条（头像/昵称/徽标/张数）；
 * - `layout="side"`：左右 62px 竖条里的竖排卡（只有头像 + 昵称首字 + 张数，窄屏不折行）。
 *
 * 他人手牌永远只给张数，不给牌面（04 §9.6）；观战/选座时整块可点。
 */
const props = withDefaults(
  defineProps<{
    seat: SeatView
    layout?: 'bar' | 'side'
    isTurn?: boolean
    isDealer?: boolean
    dealerLabel?: string
    secondsLeft?: number | null
    /** 等待开局时显示「已准备」 */
    showReady?: boolean
    /** 观战选目标 / 选空座 */
    clickable?: boolean
    pickMode?: 'spectate' | 'seat'
  }>(),
  {
    layout: 'bar',
    isTurn: false,
    isDealer: false,
    dealerLabel: '庄',
    secondsLeft: null,
    showReady: false,
    clickable: false,
    pickMode: 'spectate'
  }
)

const emit = defineEmits<{ (event: 'pick'): void }>()

const occupied = computed(() => Boolean(props.seat.login_id))
const canPick = computed(() => props.clickable && (props.pickMode === 'seat' ? !occupied.value : occupied.value))
const initial = computed(() => (props.seat.display_name || '?').slice(0, 1))
const total = computed(() => props.seat.total_score || 0)
const urgent = computed(() => props.secondsLeft !== null && props.secondsLeft <= 5)
const side = computed(() => props.layout === 'side')
const rankLabel = computed(() => finishedRankLabel(props.seat.rank))

const ariaLabel = computed(() => {
  if (!occupied.value) return `座位 ${props.seat.seat + 1}：空座`
  const parts = [props.seat.display_name || '牌友', `手牌 ${props.seat.hand_count} 张`]
  if (props.isTurn) parts.push('轮到他出牌')
  if (!props.seat.connected) parts.push('已断线')
  if (props.isDealer) parts.push(props.dealerLabel)
  if (rankLabel.value) parts.push(`已出完，${rankLabel.value}`)
  return parts.join('，')
})

function pick(): void {
  if (canPick.value) emit('pick')
}
</script>

<template>
  <component
    :is="clickable ? 'button' : 'div'"
    :type="clickable ? 'button' : undefined"
    :class="[
      side ? 'm-seat-side' : 'm-seat-bar',
      occupied ? '' : 'm-seat-bar-empty',
      isTurn ? (side ? 'm-seat-side-turn animate-breathe' : 'm-seat-bar-turn animate-breathe') : '',
      canPick ? 'cursor-pointer' : ''
    ]"
    :aria-label="ariaLabel"
    :disabled="clickable ? !canPick : undefined"
    @click="pick"
  >
    <span class="m-seat-avatar" :class="occupied ? 'm-seat-avatar-on' : 'm-seat-avatar-off'">
      <UserRound v-if="!occupied" class="h-3 w-3" />
      <template v-else>{{ initial }}</template>
    </span>

    <template v-if="side">
      <span class="w-full truncate text-[10px] leading-tight text-cream-100">
        {{ occupied ? seat.display_name || '牌友' : '空座' }}
      </span>
      <span v-if="occupied" class="font-num text-[10px] leading-none text-ink-300/80">
        {{ seat.hand_count }} 张
      </span>
      <span v-else-if="canPick" class="text-[9px] leading-none text-gold-200">点击</span>
      <span v-if="isDealer" class="m-seat-badge m-seat-badge-dealer">{{ dealerLabel }}</span>
      <span v-if="rankLabel" class="m-seat-badge m-seat-badge-rank">{{ rankLabel }}</span>
      <span v-if="occupied && !seat.connected" class="m-seat-badge m-seat-badge-offline">
        <WifiOff class="h-2 w-2" />断线
      </span>
      <span v-if="isTurn && secondsLeft !== null" class="m-seat-timer" :class="urgent ? 'm-seat-timer-urgent' : ''">
        <Timer class="h-2.5 w-2.5" />{{ secondsLeft }}s
      </span>
    </template>

    <template v-else>
      <div class="min-w-0 flex-1">
        <p class="flex min-w-0 items-center gap-1">
          <span class="truncate text-[11px] font-medium text-cream-100">
            {{ occupied ? seat.display_name || '牌友' : '空座' }}
          </span>
          <span v-if="isDealer" class="m-seat-badge m-seat-badge-dealer">{{ dealerLabel }}</span>
          <span v-if="seat.is_host" class="m-seat-badge m-seat-badge-host">
            <Crown class="h-2 w-2" />
          </span>
          <span v-if="showReady && seat.ready" class="m-seat-badge m-seat-badge-ready">
            <CheckCircle2 class="h-2 w-2" />已准备
          </span>
          <span v-if="rankLabel" class="m-seat-badge m-seat-badge-rank">
            已出完·{{ rankLabel }}
          </span>
          <span v-if="occupied && !seat.connected" class="m-seat-badge m-seat-badge-offline">
            <WifiOff class="h-2 w-2" />断线
          </span>
        </p>
        <p v-if="occupied" class="mt-0.5 flex items-center gap-2 font-num text-[9px] leading-none text-ink-300/70">
          <span>{{ seat.hand_count }} 张</span>
          <span :class="total >= 0 ? 'text-jade-400' : 'text-vermilion-400'">
            {{ total > 0 ? '+' : '' }}{{ total }}
          </span>
        </p>
        <p v-else class="mt-0.5 text-[9px] leading-none" :class="canPick ? 'text-gold-200' : 'text-ink-300/45'">
          {{ canPick ? '点击入座' : '等待入座' }}
        </p>
      </div>
      <span v-if="isTurn && secondsLeft !== null" class="m-seat-timer" :class="urgent ? 'm-seat-timer-urgent' : ''">
        <Timer class="h-2.5 w-2.5" />{{ secondsLeft }}s
      </span>
    </template>
  </component>
</template>
