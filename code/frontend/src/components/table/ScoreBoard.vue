<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Copy, LogOut, MessageSquare, Power, Wifi, WifiOff } from 'lucide-vue-next'

import ModalShell from '../common/ModalShell.vue'
import type { MatchView, RoomBrief, SeatView, ViewerCapability } from '../../types'

/**
 * 桌头（05 §4.5.1）。
 *
 * 房名 · 邀请码 · 玩法族/模板 · 庄家（拱猪为首引）· 副数 · 连接；
 * 拱猪额外常驻累计分与已亮牌数（05 §4.5.2）。收桌要二次确认并写明操作人身份。
 */
const props = withDefaults(
  defineProps<{
    room: RoomBrief | null
    status?: string
    connected?: boolean
    connectionDetail?: string
    seats?: SeatView[]
    firstLeadSeat?: number | null
    deckCount?: number
    roundNo?: number
    match?: MatchView | null
    viewer?: ViewerCapability | null
    chatOpen?: boolean
  }>(),
  {
    status: 'waiting',
    connected: false,
    connectionDetail: '',
    seats: () => [],
    firstLeadSeat: null,
    deckCount: 2,
    roundNo: 0,
    match: null,
    viewer: null,
    chatOpen: false
  }
)

const emit = defineEmits<{
  (event: 'leave'): void
  (event: 'end'): void
  (event: 'toggle-chat'): void
}>()

const copied = ref(false)
const confirmOpen = ref(false)

const isGongzhu = computed(() => props.room?.rule_family_code === 'gongzhu')
const dealerSeat = computed(() => props.firstLeadSeat)
const dealerName = computed(() => {
  if (dealerSeat.value === null || dealerSeat.value === undefined) return '—'
  return props.seats[dealerSeat.value]?.display_name || `座位${dealerSeat.value + 1}`
})
const canEnd = computed(() => Boolean(props.viewer?.can_end_game))
const operatorRole = computed(() => {
  if (props.viewer?.is_host) return '房主'
  if (props.viewer?.member_role === 'OWNER') return '群主'
  if (props.viewer?.member_role === 'ADMIN') return '群管理员'
  return '本连接'
})
const roundText = computed(() => {
  const limit = props.match?.round_limit || 0
  const current = props.match?.round_no ?? props.roundNo
  return limit > 0 ? `${current}/${limit}` : `${current || '—'}`
})
const revealedTotal = computed(() =>
  props.seats.reduce(
    (total, seat) => total + (seat.reveal?.bright || 0) + (seat.reveal?.dim || 0),
    0
  )
)
const brightTotal = computed(() =>
  props.seats.reduce((total, seat) => total + (seat.reveal?.bright || 0), 0)
)
const dimTotal = computed(() =>
  props.seats.reduce((total, seat) => total + (seat.reveal?.dim || 0), 0)
)
const scoreStrip = computed(() =>
  props.seats.map((seat, index) => ({
    seat: index,
    name: seat.display_name || `座位${index + 1}`,
    total: seat.total_score || 0,
    occupied: Boolean(seat.login_id)
  }))
)

const STATUS_TEXT: Record<string, string> = {
  waiting: '等待开始',
  playing: '对局中',
  settled: '本局结算',
  finished: '本场结束',
  closed: '房间已关闭'
}

async function copyInvite(): Promise<void> {
  const code = props.room?.room_code || ''
  if (!code) return
  try {
    await navigator.clipboard.writeText(code)
    copied.value = true
    window.setTimeout(() => {
      copied.value = false
    }, 1600)
  } catch {
    copied.value = false
  }
}

function confirmEnd(): void {
  confirmOpen.value = false
  emit('end')
}
</script>

<template>
  <header class="score-board">
    <div class="flex min-w-0 flex-1 items-center gap-2">
      <div class="min-w-0">
        <p class="flex items-center gap-1.5">
          <span class="truncate text-[13px] font-semibold text-cream-100 sm:text-sm">
            {{ room?.room_name || '牌桌' }}
          </span>
          <span
            class="shrink-0 rounded-full border px-1.5 py-0.5 text-[10px]"
            :class="
              status === 'playing'
                ? 'border-gold-400/55 bg-gold-400/12 text-gold-300'
                : status === 'closed' || status === 'finished'
                  ? 'border-cream-100/15 bg-cream-100/5 text-ink-300/60'
                  : 'border-jade-400/50 bg-jade-500/12 text-jade-400'
            "
          >
            {{ STATUS_TEXT[status] || status }}
          </span>
        </p>
        <p class="mt-0.5 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] text-ink-300/60">
          <span class="badge-family">{{ room?.rule_family_name || room?.rule_family_code || '玩法族' }}</span>
          <span class="truncate">{{ room?.rule_name || '模板已冻结' }}</span>
        </p>
      </div>
    </div>

    <button
      type="button"
      class="invite-chip"
      :title="copied ? '已复制邀请码' : '点击复制邀请码'"
      :aria-label="`邀请码 ${room?.room_code || ''}，点击复制`"
      @click="copyInvite"
    >
      <span class="text-[9px] tracking-[0.2em] text-ink-300/55">邀请码</span>
      <span class="font-num text-[15px] tracking-[0.18em] text-gold-300">{{ room?.room_code || '------' }}</span>
      <Check v-if="copied" class="h-3 w-3 text-jade-400" />
      <Copy v-else class="h-3 w-3 text-ink-300/50" />
    </button>

    <dl class="score-stats">
      <div>
        <dt>副数</dt>
        <dd>{{ deckCount }}</dd>
      </div>
      <div>
        <dt>局数</dt>
        <dd>{{ roundText }}</dd>
      </div>
      <div>
        <dt>{{ isGongzhu ? '首引' : '庄家' }}</dt>
        <dd class="max-w-[72px] truncate">{{ dealerName }}</dd>
      </div>
      <div v-if="isGongzhu">
        <dt>已亮</dt>
        <dd>
          <span class="text-gold-300">{{ brightTotal }}</span>
          <span class="text-ink-300/50">/</span>
          <span class="text-amber-400">{{ dimTotal }}</span>
          <span class="ml-0.5 text-[10px] text-ink-300/45">共 {{ revealedTotal }}</span>
        </dd>
      </div>
      <div v-else-if="match?.target_score">
        <dt>目标</dt>
        <dd>{{ match.target_score }}</dd>
      </div>
    </dl>

    <div class="flex items-center gap-1.5">
      <span
        class="flex items-center gap-1 text-[10px]"
        :class="connected ? 'text-jade-400' : 'text-vermilion-400'"
        :title="connectionDetail || (connected ? '已连接' : '连接已断开')"
      >
        <Wifi v-if="connected" class="h-3 w-3" />
        <WifiOff v-else class="h-3 w-3" />
        <span class="hidden sm:inline">{{ connected ? '已连接' : '断线' }}</span>
      </span>
      <button
        type="button"
        class="btn-ghost rounded-lg p-1.5 lg:hidden"
        :aria-label="chatOpen ? '收起聊天' : '打开聊天'"
        @click="emit('toggle-chat')"
      >
        <MessageSquare class="h-4 w-4" />
      </button>
      <button
        v-if="canEnd"
        type="button"
        class="btn-danger-ghost hidden items-center gap-1 rounded-lg px-2 py-1.5 text-[11px] sm:flex"
        @click="confirmOpen = true"
      >
        <Power class="h-3 w-3" />
        收桌
      </button>
      <button
        type="button"
        class="btn-ghost flex items-center gap-1 rounded-lg px-2 py-1.5 text-[11px]"
        aria-label="离开牌桌"
        @click="emit('leave')"
      >
        <LogOut class="h-3 w-3" />
        <span class="hidden sm:inline">离开</span>
      </button>
    </div>

    <!-- 累计分条：拱猪桌头常驻（05 §4.5.2） -->
    <div v-if="isGongzhu" class="score-strip">
      <span
        v-for="item in scoreStrip"
        :key="item.seat"
        class="score-strip-item"
        :class="item.occupied ? '' : 'opacity-45'"
      >
        <span class="max-w-[64px] truncate text-ink-300/65">{{ item.name }}</span>
        <span
          class="font-num"
          :class="item.total > 0 ? 'text-jade-400' : item.total < 0 ? 'text-vermilion-400' : 'text-ink-300/70'"
        >
          {{ item.total > 0 ? '+' : '' }}{{ item.total }}
        </span>
      </span>
    </div>

    <ModalShell
      :open="confirmOpen"
      title="确认收桌？"
      subtitle="本场将结束：已完成的局保留，未结算的一局作废，房间随即关闭。"
      max-width="max-w-md"
      @close="confirmOpen = false"
    >
      <p class="text-[13px] leading-relaxed text-ink-300/80">
        操作人：<span class="text-cream-100">{{ operatorRole }}</span>。
        收桌后所有玩家回到大厅，邀请码不再复用。
      </p>
      <template #footer>
        <div class="flex justify-end gap-2 pb-3">
          <button type="button" class="btn-ghost rounded-xl px-3 py-2 text-[13px]" @click="confirmOpen = false">
            取消
          </button>
          <button type="button" class="btn-danger-ghost rounded-xl px-3 py-2 text-[13px]" @click="confirmEnd">
            确认收桌
          </button>
        </div>
      </template>
    </ModalShell>
  </header>
</template>
