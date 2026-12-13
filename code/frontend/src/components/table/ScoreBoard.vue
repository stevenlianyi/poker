<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Copy, LogOut, MessageSquare, Power, Volume2, VolumeX, Wifi, WifiOff, X } from 'lucide-vue-next'

import { previewSound } from '../../audio/audioManager'
import { setChatSound, setSoundEnabled, setSoundVolume, soundPrefs, soundPrefsError } from '../../audio/soundPrefs'
import ModalShell from '../common/ModalShell.vue'
import type {
  MatchView,
  RoomBrief,
  ScoreView,
  SeatView,
  TributeView,
  TrumpView,
  ViewerCapability,
  WildView
} from '../../types'

/**
 * 桌头（05 §4.5.1）。
 *
 * 房名 · 邀请码 · 玩法族/模板 · 庄家（拱猪为首引）· 副数 · 连接；
 * 拱猪额外常驻累计分与已亮牌数（05 §4.5.2）；
 * 升级(双扣) 常驻级牌、主花色/无主、庄家、本局闲家分与抠底提示位（05 §4.5.2）。
 * 掼蛋常驻级牌、逢人配（红桃级牌）、上下游、贡牌状态（05 §4.5.2）。
 * 收桌要二次确认并写明操作人身份。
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
    /** 升级(双扣)：主牌口径与记分口径（服务端 `trump` / `score` 段） */
    trump?: TrumpView | null
    score?: ScoreView | null
    /** 掼蛋：逢人配口径与贡牌状态（服务端 `wild` / `tribute` 段） */
    wild?: WildView | null
    tribute?: TributeView | null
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
    chatOpen: false,
    trump: null,
    score: null,
    wild: null,
    tribute: null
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
  previewSound('play')
}

const isGongzhu = computed(() => props.room?.rule_family_code === 'gongzhu')
const isShuangkou = computed(() => props.room?.rule_family_code === 'shuangkou')
const isGuandan = computed(() => props.room?.rule_family_code === 'guandan')
/** 按级别打的三族（升级/掼蛋）：桌头用「打 x」而不是累计分 */
const isLevelFamily = computed(() => isShuangkou.value || isGuandan.value)
const dealerSeat = computed(() => {
  if (isShuangkou.value) {
    const value = props.score?.dealer_seat ?? props.match?.dealer_seat
    return typeof value === 'number' ? value : null
  }
  return props.firstLeadSeat
})
const dealerName = computed(() => {
  if (dealerSeat.value === null || dealerSeat.value === undefined) return '—'
  return props.seats[dealerSeat.value]?.display_name || `座位${dealerSeat.value + 1}`
})
/** 级牌数值 → 牌面文案（11–14 记作 J/Q/K/A，其余照数字） */
function levelText(value: number | null | undefined): string {
  if (!value) return '—'
  const table: Record<number, string> = { 11: 'J', 12: 'Q', 13: 'K', 14: 'A' }
  return table[value] || String(value)
}
const levelLabel = computed(() => {
  if (props.trump?.level_label) return props.trump.level_label
  const value = props.score?.level_no ?? props.match?.level_no
  return value ? levelText(Number(value)) : '—'
})
const trumpLabel = computed(() => {
  const view = props.trump
  if (!view) return '—'
  if (view.no_trump) return '无主'
  const glyph = view.suit_glyph || ''
  const name = view.suit_name || view.suit || ''
  return `${glyph} ${name}`.trim()
})
const defenderPoints = computed(() => Number(props.score?.defender_points || 0))
const squeezeText = computed(() => {
  const value = props.score?.squeeze
  if (!value) return '—'
  return value.triggered ? `抠底 ${value.score}` : '保底 0'
})
/** 掼蛋：级牌文案（`wild.label` 去掉花色字形，缺字段退回数字） */
const guandanLevelLabel = computed(() => {
  const label = props.wild?.label || ''
  if (label) return label.replace(/^[♥♠♣♦]\s*/u, '')
  const value = props.score?.level_no ?? props.match?.level_no
  return value ? levelText(Number(value)) : '—'
})
/** 掼蛋：逢人配口径（红桃级牌，永远按原牌展示） */
const wildText = computed(() => {
  const view = props.wild
  if (!view) return '—'
  return view.label || `♥${view.rank}`
})
/** 掼蛋：贡牌状态（服务端 `tribute.mode / resisted / open`，不推断规则） */
const tributeText = computed(() => {
  const view = props.tribute
  if (!view || view.mode === 'none') return '不进贡'
  if (view.resisted) return '抗贡'
  const base = view.mode === 'double' ? '双下' : '单下'
  return view.open ? `${base} · 进行中` : base
})
/** 掼蛋：当前已出完的上下游（服务端 `seats[].rank`，1=头游 4=末游） */
function rankName(rank: number): string {
  const seat = props.seats.find((item) => Number(item.rank || 0) === rank)
  if (!seat) return '—'
  return seat.display_name || `座位${seat.seat + 1}`
}
const upstreamName = computed(() => rankName(1))
const downstreamName = computed(() => rankName(4))
/** 掼蛋：各队打 A 不过次数（全 0 时不展示） */
const aceFailText = computed(() => {
  const list = props.match?.ace_fail
  if (!Array.isArray(list) || !list.some((count) => Number(count) > 0)) return ''
  return list.map((count, index) => `队${index + 1} ${Number(count)} 次`).join(' / ')
})
const levelStrip = computed(() =>
  props.seats.map((seat, index) => ({
    seat: index,
    name: seat.display_name || `座位${index + 1}`,
    level: seat.total_score || 0,
    occupied: Boolean(seat.login_id)
  }))
)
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

    <dl class="score-stats flex-wrap">
      <div>
        <dt>副数</dt>
        <dd>{{ deckCount }}</dd>
      </div>
      <div>
        <dt>局数</dt>
        <dd>{{ roundText }}</dd>
      </div>
      <div>
        <dt>{{ isGongzhu || isGuandan ? '首引' : '庄家' }}</dt>
        <dd class="max-w-[72px] truncate">{{ dealerName }}</dd>
      </div>
      <template v-if="isShuangkou">
        <div>
          <dt>打</dt>
          <dd class="text-gold-300">{{ levelLabel }}</dd>
        </div>
        <div>
          <dt>主</dt>
          <dd>
            <span v-if="trump?.no_trump" class="badge-trump">无主 · 仅大小王</span>
            <span v-else class="text-gold-300">{{ trumpLabel }}</span>
          </dd>
        </div>
        <div>
          <dt>闲家分</dt>
          <dd class="font-num">{{ defenderPoints }}</dd>
        </div>
        <div>
          <dt>抠底</dt>
          <dd class="font-num" :class="score?.squeeze?.triggered ? 'text-vermilion-400' : 'text-ink-300/70'">
            {{ squeezeText }}
          </dd>
        </div>
      </template>
      <div v-else-if="isGongzhu">
        <dt>已亮</dt>
        <dd>
          <span class="text-gold-300">{{ brightTotal }}</span>
          <span class="text-ink-300/50">/</span>
          <span class="text-amber-400">{{ dimTotal }}</span>
          <span class="ml-0.5 text-[10px] text-ink-300/45">共 {{ revealedTotal }}</span>
        </dd>
      </div>
      <template v-else-if="isGuandan">
        <div>
          <dt>打</dt>
          <dd class="text-gold-300">{{ guandanLevelLabel }}</dd>
        </div>
        <div>
          <dt>逢人配</dt>
          <dd>
            <span class="badge-wild">{{ wildText }} 配</span>
          </dd>
        </div>
        <div>
          <dt>贡牌</dt>
          <dd :class="tribute?.resisted ? 'text-vermilion-400' : tribute?.open ? 'text-gold-300' : 'text-ink-300/70'">
            {{ tributeText }}
          </dd>
        </div>
        <div>
          <dt>上游</dt>
          <dd class="max-w-[72px] truncate">{{ upstreamName }}</dd>
        </div>
        <div>
          <dt>下游</dt>
          <dd class="max-w-[72px] truncate">{{ downstreamName }}</dd>
        </div>
        <div v-if="aceFailText">
          <dt>打 A 未过</dt>
          <dd class="text-vermilion-400">{{ aceFailText }}</dd>
        </div>
      </template>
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

    <!-- 级别条：升级(双扣) / 掼蛋 桌头常驻两队当前级别（05 §4.5.2） -->
    <div v-if="isLevelFamily" class="score-strip">
      <span
        v-for="item in levelStrip"
        :key="`level-${item.seat}`"
        class="score-strip-item"
        :class="item.occupied ? '' : 'opacity-45'"
      >
        <span class="max-w-[64px] truncate text-ink-300/65">{{ item.name }}</span>
        <span class="font-num text-gold-300">打 {{ levelText(item.level) }}</span>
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
