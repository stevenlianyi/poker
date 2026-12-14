<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle2, Crown, Eye, Timer, UserRound, WifiOff } from 'lucide-vue-next'

import CardFace from '../CardFace.vue'
import type { SeatView } from '../../types'

/**
 * 单个座位（05 §4.5.1）。
 *
 * 三种形态，`position` 决定：
 * - `top` → `.seat-plate`：贴毡面顶部居中（≤440px），只留头像/昵称/徽标/张数；
 * - `left` / `right` → `.seat-side`：左右留白带（96–140px）里的横卡，带累计分/本局分；
 * - `self` → 内联小条（毡面底部左侧），手牌另起一行居中。
 *
 * 昵称、身份徽标（房主/群主/客队/庄家/首引/观战人数）、手牌张数、连接状态；
 * 轮到该座 `breathe` 光环；倒计时只在服务端给了 `deadline` 时渲染（≤5s 变红）。
 */
const props = withDefaults(
  defineProps<{
    seat: SeatView
    /** 相对本人的方位：上/左/右/自己 */
    position?: 'top' | 'left' | 'right' | 'self'
    isTurn?: boolean
    /** 庄家（升级）/ 首引（拱猪） */
    isDealer?: boolean
    /** 徽标文案：升级「庄」、拱猪「引」 */
    dealerLabel?: string
    /** 仅本人可判定：群主徽标（协议未下发他人群角色） */
    isGroupOwner?: boolean
    secondsLeft?: number | null
    /** 兼容旧调用：牌位形态已由 `position` 决定 */
    compact?: boolean
    /** 观战选目标 / 等待阶段选空座 */
    clickable?: boolean
    pickMode?: 'spectate' | 'seat'
  }>(),
  {
    position: 'self',
    isTurn: false,
    isDealer: false,
    dealerLabel: '庄',
    isGroupOwner: false,
    secondsLeft: null,
    compact: false,
    clickable: false,
    pickMode: 'spectate'
  }
)

const emit = defineEmits<{ (event: 'pick'): void }>()

const occupied = computed(() => Boolean(props.seat.login_id))
/** 观战模式选已占座；选座模式选空座 */
const canPick = computed(() =>
  props.clickable && (props.pickMode === 'seat' ? !occupied.value : occupied.value)
)
const initial = computed(() => (props.seat.display_name || '?').slice(0, 1))
/** 牌背只在自己这一条上画（左右带太窄，张数用文字表达） */
const backs = computed(() =>
  props.position === 'self' ? Math.min(Math.max(props.seat.hand_count, 0), 4) : 0
)
const total = computed(() => props.seat.total_score || 0)
const roundScore = computed(() => props.seat.round_score || 0)
const bright = computed(() => props.seat.reveal?.bright || 0)
const dim = computed(() => props.seat.reveal?.dim || 0)
const viewerCount = computed(() => props.seat.spectator_count || 0)

/** 掼蛋：本局名次（服务端 `rank`，1=头游 4=末游；0=未出完） */
const rankLabel = computed(() => {
  const rank = Number(props.seat.rank || 0)
  if (rank === 1) return '上游'
  if (rank === 2) return '二游'
  if (rank === 3) return '三游'
  if (rank === 4) return '下游'
  return ''
})
/** 掼蛋：报牌（服务端 `report`，阈值由规则定，前端只显示徽标） */
const reportLabel = computed(() => (props.seat.report ? `报 ${props.seat.hand_count}` : ''))

const urgent = computed(() => props.secondsLeft !== null && props.secondsLeft <= 5)

const ariaLabel = computed(() => {
  if (!occupied.value) return `座位 ${props.seat.seat + 1}：空座`
  const parts = [props.seat.display_name || '牌友', `手牌 ${props.seat.hand_count} 张`]
  if (props.isTurn) parts.push('轮到他出牌')
  if (!props.seat.connected) parts.push('已断线')
  if (props.isDealer) parts.push('庄家')
  if (rankLabel.value) parts.push(rankLabel.value)
  if (reportLabel.value) parts.push('已报牌')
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
      position === 'top' ? 'seat-plate' : position === 'self' ? 'seat-box' : 'seat-side',
      position === 'top' ? 'seat-plate-top' : '',
      position === 'left' ? 'seat-side-left' : '',
      position === 'right' ? 'seat-side-right' : '',
      occupied ? '' : 'seat-empty',
      isTurn ? 'seat-turn animate-breathe' : '',
      canPick ? 'seat-pickable' : ''
    ]"
    :aria-label="ariaLabel"
    :disabled="clickable ? !canPick : undefined"
    @click="pick"
  >
    <span class="seat-avatar" :class="occupied ? 'seat-avatar-on' : 'seat-avatar-off'">
      <UserRound v-if="!occupied" class="h-3.5 w-3.5" />
      <template v-else>{{ initial }}</template>
    </span>

    <div class="min-w-0 flex-1">
      <p class="flex min-w-0 flex-wrap items-center gap-1">
        <span class="truncate text-[12px] font-medium text-cream-100 sm:text-[13px]" :title="seat.display_name || '牌友'">
          {{ occupied ? seat.display_name || '牌友' : '空座' }}
        </span>
        <span v-if="isDealer" class="seat-badge seat-badge-dealer" title="庄家/首引">{{ dealerLabel }}</span>
        <span v-if="seat.is_host" class="seat-badge seat-badge-host" title="房主">
          <Crown class="h-2.5 w-2.5" />房主
        </span>
        <span v-if="isGroupOwner" class="seat-badge badge-group">群主</span>
        <span v-if="seat.is_guest" class="seat-badge badge-guest">客队</span>
        <span v-if="seat.ready && position === 'top'" class="seat-badge seat-badge-ready">
          <CheckCircle2 class="h-2.5 w-2.5" />已准备
        </span>
        <span v-if="rankLabel" class="seat-badge seat-badge-rank" :title="`本局名次：${rankLabel}`">
          {{ rankLabel }}
        </span>
        <span v-if="reportLabel" class="seat-badge seat-badge-report" title="报牌：剩余张数已到报牌阈值">
          {{ reportLabel }}
        </span>
        <span v-if="!seat.connected && occupied" class="seat-badge seat-badge-offline">
          <WifiOff class="h-2.5 w-2.5" />断线
        </span>
      </p>

      <p v-if="occupied" class="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] text-ink-300/70">
        <span>{{ seat.hand_count }} 张</span>
        <span v-if="bright > 0" class="text-gold-300">明 {{ bright }}</span>
        <span v-if="dim > 0" class="text-amber-400">暗 {{ dim }}</span>
        <span
          v-if="viewerCount > 0"
          class="flex items-center gap-0.5 text-gold-400/80"
          :title="`${viewerCount} 人围观`"
        >
          <Eye class="h-2.5 w-2.5" />{{ viewerCount }}
        </span>
      </p>

      <p v-else class="mt-0.5" :class="canPick ? 'text-[11px] font-semibold text-gold-200' : 'text-[10px] text-ink-300/45'">
        {{ canPick ? '点击入座' : '等待入座' }}
      </p>

      <p
        v-if="occupied && position !== 'top'"
        class="seat-score mt-0.5 flex flex-wrap items-center gap-1.5 font-num text-[11px] leading-none"
      >
        <span :class="total >= 0 ? 'text-jade-400' : 'text-vermilion-400'">
          {{ total > 0 ? '+' : '' }}{{ total }}
        </span>
        <span v-if="roundScore !== 0" class="text-ink-300/60">
          本局 {{ roundScore > 0 ? '+' : '' }}{{ roundScore }}
        </span>
      </p>
    </div>

    <!-- 他人手牌只给张数与牌背，永不给牌面（04 §9.6）；牌位(top)与左右带不占位 -->
    <div v-if="occupied && backs > 0" class="seat-backs" aria-hidden="true">
      <CardFace v-for="index in backs" :key="index" card-key="BACK_BLUE" width-class="w-[12px]" />
      <span v-if="seat.hand_count > backs" class="text-[10px] text-ink-300/60">
        +{{ seat.hand_count - backs }}
      </span>
    </div>

    <span
      v-if="isTurn && secondsLeft !== null"
      class="seat-timer"
      :class="urgent ? 'seat-timer-urgent' : ''"
      :aria-label="`剩余 ${secondsLeft} 秒`"
    >
      <Timer class="h-3 w-3" />{{ secondsLeft }}s
    </span>
  </component>
</template>
