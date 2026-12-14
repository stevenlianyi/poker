<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Copy, LogOut, MessageSquare, Power, Volume2, VolumeX, Wifi, WifiOff, X } from 'lucide-vue-next'

import { previewSoundKey } from '../../audio/useGameSounds'
import { setChatSound, setSoundEnabled, setSoundVolume, soundPrefs, soundPrefsError } from '../../audio/soundPrefs'
import ModalShell from '../common/ModalShell.vue'
import type { MatchView, RoomBrief, SeatView, ViewerCapability } from '../../types'

/**
 * 顶栏（05 §4.5.1）：**单行**，左右两组。
 *
 * - 左组：房名 + 状态 · 邀请码 chip · 群徽标 · 模板胶囊；
 * - 右组：局数进度 · 庄家/首引 · 余牌 · 连接 · 聊天 / 音效 / 收桌 / 离开。
 *
 * 族内信息（打/主/闲家分、累计分、逢人配…）不在这里占第二行，
 * 收拢为毡面右上留白带的 `.table-chip` 胶囊行（`TableChips`）。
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
const soundOpen = ref(false)

/** 音效按钮只在开面板/试听时改状态；设置写盘由 soundPrefs 防抖（08 §5） */
function onVolumeInput(event: Event): void {
  const target = event.target as HTMLInputElement
  setSoundVolume(Number(target.value))
}

function onEnabledChange(event: Event): void {
  setSoundEnabled((event.target as HTMLInputElement).checked)
}

function onChatChange(event: Event): void {
  setChatSound((event.target as HTMLInputElement).checked)
}

function preview(): void {
  previewSoundKey('play')
}

const isShuangkou = computed(() => props.room?.rule_family_code === 'shuangkou')

const dealerSeat = computed(() => {
  if (isShuangkou.value) {
    const value = props.match?.dealer_seat
    return typeof value === 'number' ? value : null
  }
  return props.firstLeadSeat
})
const dealerName = computed(() => {
  if (dealerSeat.value === null || dealerSeat.value === undefined) return '—'
  return props.seats[dealerSeat.value]?.display_name || `座位${dealerSeat.value + 1}`
})
const dealerLabel = computed(() => (isShuangkou.value ? '庄' : '引'))

const roundText = computed(() => {
  const limit = props.match?.round_limit || 0
  const current = props.match?.round_no ?? props.roundNo
  return limit > 0 ? `${current}/${limit}` : `${current || '—'}`
})

/** 余牌 = 四席手牌张数之和（服务端 `hand_count`，不推断） */
const remainingCards = computed(() =>
  props.seats.reduce((total, seat) => total + (seat.occupied === false ? 0 : seat.hand_count || 0), 0)
)

/** 模板胶囊：模板名 + 底分/副数 + 限时口径（服务端 `rule_brief`） */
const templateText = computed(() => {
  const brief = props.room?.rule_brief || {}
  const parts: string[] = []
  const basePoint = Number(brief.base_point ?? brief.level_start ?? 0)
  if (basePoint > 0) parts.push(`底分 ${basePoint}`)
  const timeout = (brief.turn_timeout || {}) as { enabled?: boolean; seconds?: number }
  parts.push(timeout.enabled && timeout.seconds ? `${timeout.seconds} 秒` : '不限时')
  return parts.join(' · ')
})

const canEnd = computed(() => Boolean(props.viewer?.can_end_game))
const operatorRole = computed(() => {
  if (props.viewer?.is_host) return '房主'
  if (props.viewer?.member_role === 'OWNER') return '群主'
  if (props.viewer?.member_role === 'ADMIN') return '群管理员'
  return '本连接'
})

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
    <!-- 左组：房名 · 邀请码 · 群徽标 · 模板胶囊 -->
    <div class="flex min-w-0 items-center gap-2">
      <p class="flex min-w-0 items-center gap-1.5">
        <span class="max-w-[30vw] truncate text-[13px] font-semibold text-cream-100 sm:text-sm">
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

      <span v-if="room?.group_name" class="badge-group hidden md:inline-flex">{{ room.group_name }}</span>

      <span class="table-chip hidden lg:inline-flex" :title="room?.rule_name || '模板已冻结'">
        <span class="table-chip-label">{{ room?.rule_family_name || room?.rule_family_code || '玩法族' }}</span>
        <span class="truncate text-[11px] text-cream-100">{{ room?.rule_name || '模板已冻结' }}</span>
        <span class="table-chip-value text-ink-300/70">{{ templateText }}</span>
      </span>
    </div>

    <!-- 右组：局数 · 庄家/首引 · 余牌 · 连接 · 入口 -->
    <div class="ml-auto flex shrink-0 items-center gap-2 text-[11px] text-ink-300/75">
      <span class="hidden items-center gap-1 sm:flex" title="本场局数进度">
        <span class="text-ink-300/50">第</span>
        <span class="font-num text-cream-100">{{ roundText }}</span>
        <span class="text-ink-300/50">局</span>
      </span>
      <span class="hidden items-center gap-1 md:flex" :title="`${dealerLabel}家`">
        <span class="text-ink-300/50">{{ dealerLabel }}</span>
        <span class="max-w-[72px] truncate text-cream-100">{{ dealerName }}</span>
      </span>
      <span class="hidden items-center gap-1 md:flex" title="四席余牌合计">
        <span class="text-ink-300/50">余牌</span>
        <span class="font-num text-cream-100">{{ remainingCards }}</span>
      </span>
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
        class="btn-ghost rounded-lg p-1.5"
        :class="chatOpen ? 'ring-1 ring-gold-300' : ''"
        :aria-label="chatOpen ? '收起聊天' : '打开聊天'"
        :aria-expanded="chatOpen"
        @click="emit('toggle-chat')"
      >
        <MessageSquare class="h-4 w-4" />
      </button>

      <!-- 音效入口（08 §5）：总开关 / 音量 / 试听 / 聊天子开关 -->
      <div class="relative">
        <button
          type="button"
          class="btn-ghost flex items-center gap-1 rounded-lg px-2 py-1.5 text-[11px]"
          :aria-label="soundPrefs.enabled ? '音效设置，当前开启' : '音效设置，当前关闭'"
          :aria-expanded="soundOpen"
          @click="soundOpen = !soundOpen"
        >
          <VolumeX v-if="!soundPrefs.enabled || soundPrefs.volume === 0" class="h-4 w-4" />
          <Volume2 v-else class="h-4 w-4" />
          <span class="hidden sm:inline">音效</span>
        </button>
        <div
          v-if="soundOpen"
          class="absolute right-0 top-full z-30 mt-1 w-60 rounded-xl border border-gold-400/25 bg-ink-900/95 p-3 shadow-xl backdrop-blur"
          role="dialog"
          aria-label="音效设置"
        >
          <div class="mb-2 flex items-center justify-between">
            <span class="text-[12px] font-medium text-cream-100">音效</span>
            <button
              type="button"
              class="rounded p-0.5 text-ink-300/70 hover:text-cream-100"
              aria-label="关闭音效设置"
              @click="soundOpen = false"
            >
              <X class="h-3.5 w-3.5" />
            </button>
          </div>

          <label class="mb-2 flex items-center justify-between gap-2 text-[11px] text-ink-300">
            <span>总开关</span>
            <input
              type="checkbox"
              class="h-3.5 w-3.5 accent-gold-400"
              :checked="soundPrefs.enabled"
              aria-label="音效总开关"
              @change="onEnabledChange"
            />
          </label>

          <label class="mb-1 flex items-center justify-between text-[11px] text-ink-300">
            <span>音量</span>
            <span class="font-num text-gold-300">{{ soundPrefs.volume }}</span>
          </label>
          <input
            type="range"
            class="mb-2 w-full accent-gold-400"
            min="0"
            max="100"
            step="5"
            :value="soundPrefs.volume"
            aria-label="音效音量，0 到 100，步进 5"
            @input="onVolumeInput"
          />

          <div class="mb-2 flex items-center gap-2">
            <button
              type="button"
              class="btn-ghost flex-1 rounded-lg px-2 py-1.5 text-[11px]"
              aria-label="试听出牌音效"
              @click="preview"
            >
              试听
            </button>
          </div>

          <label class="flex items-center justify-between gap-2 text-[11px] text-ink-300">
            <span>聊天提示音</span>
            <input
              type="checkbox"
              class="h-3.5 w-3.5 accent-gold-400"
              :checked="soundPrefs.chat"
              aria-label="聊天提示音开关"
              @change="onChatChange"
            />
          </label>

          <p v-if="soundPrefsError" class="mt-2 text-[10px] text-vermilion-400" role="status">
            {{ soundPrefsError }}
          </p>
          <p class="mt-2 text-[10px] leading-snug text-ink-300/50">
            音效只是提示，状态仍以文字与角标为准。
          </p>
        </div>
      </div>

      <button
        v-if="canEnd"
        type="button"
        class="btn-danger-ghost flex items-center gap-1 rounded-lg px-2 py-1.5 text-[11px]"
        @click="confirmOpen = true"
      >
        <Power class="h-3 w-3" />
        <span class="hidden sm:inline">收桌</span>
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
