<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  CheckCircle2,
  ClipboardList,
  Eye,
  Home,
  Loader2,
  MessageSquare,
  MoreHorizontal,
  Play,
  Power,
  Timer,
  Volume2,
  VolumeX,
  Wifi,
  WifiOff
} from 'lucide-vue-next'

import ChatDrawer from '../../components/table/ChatDrawer.vue'
import { previewSound } from '../../audio/audioManager'
import { setSoundEnabled, setSoundVolume, soundPrefs } from '../../audio/soundPrefs'
import ActionBar from '../../components/table/ActionBar.vue'
import BidPanel from '../../components/table/BidPanel.vue'
import ExposedZone from '../../components/table/ExposedZone.vue'
import GameOverOverlay from '../../components/table/GameOverOverlay.vue'
import HandCards from '../../components/table/HandCards.vue'
import ResultModal from '../../components/table/ResultModal.vue'
import SpectatePanel from '../../components/table/SpectatePanel.vue'
import { useAuthStore } from '../../stores/auth'
import { useGameStore } from '../../stores/game'
import { useHandOrganize } from '../../composables/useHandOrganize'
import type { LegalAction } from '../../types'
import type { HandSortMode } from '../../utils/cards'
import { finishedRankLabel } from '../../utils/cards'
import LandscapeGate from '../components/LandscapeGate.vue'
import MobileSheet from '../components/MobileSheet.vue'
import MobileSeatChip from '../components/table/MobileSeatChip.vue'
import { useOrientation } from '../composables/useOrientation'

/**
 * 手机牌桌（05 §4.9，横屏）。
 *
 * 纵向三段：顶栏信息带 → 左右 62px 竖条 + 对家横条 + 中央内层摊牌 → 自己小条 + 手牌，
 * 再加一条**独立的底部动作槽**。动作条占槽位而不覆盖手牌，避免「点牌点到按钮」。
 *
 * 状态与交互与桌面 RoomView 完全一致（同一个 game store、同一套 WS 协议），
 * 只有排布不同：先点牌选中，再按「出牌」确认；四方位摊牌顺序不变
 * （对家上 / 左家左 / 右家右 / 自己下），手牌 48px、摊牌 44px 不压缩。
 */
const props = defineProps<{ code: string }>()

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const game = useGameStore()
const { exitFullscreen } = useOrientation()

const SORT_KEY = 'pk_card_sort'
type SortMode = HandSortMode

function readSortMode(): SortMode {
  const stored = localStorage.getItem(SORT_KEY)
  return stored === 'suit' || stored === 'trump' ? stored : 'rank'
}

const roomCode = computed(() => String(route.params.code || props.code || ''))
const sortMode = ref<SortMode>(readSortMode())
const selected = ref<string[]>([])
const chatOpen = ref(false)
const moreOpen = ref(false)
const resultOpen = ref(false)
const spectateOpen = ref(false)
const timeoutChoice = ref(0)

const isGongzhu = computed(() => game.room?.rule_family_code === 'gongzhu')
const isShuangkou = computed(() => game.room?.rule_family_code === 'shuangkou')
const isGuandan = computed(() => game.room?.rule_family_code === 'guandan')
const isLevelFamily = computed(() => isShuangkou.value || isGuandan.value)
const {
  candidates: organizeCandidates,
  candidate: organizeCandidate,
  active: organizeActive,
  label: organizeLabel,
  title: organizeTitle,
  cycle: cycleOrganize,
  clear: clearOrganize
} = useHandOrganize({
  hand: () => game.hand,
  family: () => game.room?.rule_family_code || '',
  trump: () => game.trump,
  wild: () => game.wild,
  roundKey: () => game.roundNo,
  roomKey: () => roomCode.value
})

/** 庄家：拱猪/掼蛋是首引位，升级(双扣) 是服务端定的庄家座位 */
const dealerSeat = computed(() => {
  if (isShuangkou.value) return game.dealerSeat
  if (isGuandan.value) return game.firstLeadSeat ?? game.tribute?.first_lead ?? null
  return game.firstLeadSeat
})
const dealerLabel = computed(() => (isGongzhu.value || isGuandan.value ? '引' : '庄'))

/** 视角座位：在座本人 / 观战目标（观战以被关注者为底边本家） */
const anchorSeat = computed(() => game.lookSeat ?? 0)
const topSeat = computed(() => game.seats[(anchorSeat.value + 2) % 4])
const rightSeat = computed(() => game.seats[(anchorSeat.value + 1) % 4])
const leftSeat = computed(() => game.seats[(anchorSeat.value + 3) % 4])
const selfSeatView = computed(() => game.seats[anchorSeat.value])

const isWaiting = computed(() => game.status === 'waiting')
const isSpectator = computed(() => game.isSpectator)
const spectating = computed(() => isSpectator.value && Boolean(game.spectate))
const canPickSeat = computed(() => game.canPickSeat)
const seatClickable = computed(() => (isSpectator.value && !spectating.value) || canPickSeat.value)
const seatPickMode = computed(() => (canPickSeat.value ? 'seat' : 'spectate'))
const spectateName = computed(() => {
  const seat = game.spectateSeat
  return seat === null ? '' : game.seatName(seat)
})
const spectateLimit = computed(() => game.spectate?.limit_per_seat || 10)
const spectateCount = computed(() => game.spectate?.viewer_count || 0)
const myReady = computed(() => Boolean(game.mySeat?.ready))
const canStart = computed(() => game.isHost && game.seatedCount === 4 && game.everyoneReady)
const canInteract = computed(() => {
  if (!game.connected || game.dealing) return false
  // 亮主竞拍：四家同时可提交，不看单座位 turn（BID 阶段 turn=null）
  if (game.phase === 'bid') return game.canBid
  return game.isMyTurn
})
const playable = computed(() => [...game.playableCards])
const isGroupOwner = computed(() => game.viewer.member_role === 'OWNER')
const canEndGame = computed(() => game.canEndGame && game.status !== 'waiting')

const STATUS_TEXT: Record<string, string> = {
  waiting: '等待开始',
  playing: '对局中',
  settled: '本局结算',
  finished: '本场结束',
  closed: '房间已关闭'
}
const statusText = computed(() => STATUS_TEXT[game.status] || game.status)

const roundText = computed(() => {
  const limit = game.match?.round_limit || 0
  const current = game.match?.round_no ?? game.roundNo
  return limit > 0 ? `${current}/${limit}` : String(current || '—')
})

function levelText(value: number | null | undefined): string {
  if (!value) return '—'
  const table: Record<number, string> = { 11: 'J', 12: 'Q', 13: 'K', 14: 'A' }
  return table[value] || String(value)
}

/** 本局打几（掼蛋口径取逢人配/级牌；升级(双扣)取级牌）；拱猪不显示 */
const levelDisplay = computed(() => {
  if (isGuandan.value) {
    const label = game.wild?.label || ''
    if (label) return label.replace(/^[♥♠♣♦]\s*/u, '')
  }
  if (!isLevelFamily.value) return ''
  const value = game.scoreView?.level_no ?? game.match?.level_no
  return value ? levelText(Number(value)) : '—'
})
const levelTitle = computed(() => `本局打 ${levelDisplay.value}（级牌大于 A、小于大小王）`)

const selfName = computed(() => selfSeatView.value?.display_name || (isSpectator.value ? '观战中' : '我'))
const selfInitial = computed(() => (selfName.value || '?').slice(0, 1))
const selfTotal = computed(() => selfSeatView.value?.total_score || 0)
const selfRound = computed(() => selfSeatView.value?.round_score || 0)
const selfRankLabel = computed(() => finishedRankLabel(selfSeatView.value?.rank))
const emptyHandText = computed(() =>
  selfRankLabel.value ? `已出完 · ${selfRankLabel.value}` : '暂无手牌'
)
const brightCount = computed(() => selfSeatView.value?.reveal?.bright || 0)
const dimCount = computed(() => selfSeatView.value?.reveal?.dim || 0)

/** 升级(双扣)：结算后公开的底牌牌面（只读服务端 `detail.bottom.cards`） */
const bottomCards = computed(() => {
  const detail = (game.result?.detail || {}) as Record<string, unknown>
  const bottom = (detail.bottom || {}) as { cards?: string[] }
  return Array.isArray(bottom.cards) ? bottom.cards : []
})
const bottomOwnerSeat = computed(() => {
  const detail = (game.result?.detail || {}) as Record<string, unknown>
  const value = detail.dealer_seat ?? game.scoreView?.dealer_seat
  return typeof value === 'number' ? value : null
})

const showResult = computed(() => resultOpen.value && Boolean(game.result) && !game.gameOverVisible)
const showGameOver = computed(() => game.gameOverVisible && !game.roomGone)
const showRoomGone = computed(() => (game.roomGone || game.roomClosed) && !showGameOver)
/** 首帧还没拿到快照时 `selfSeat` 为空，不能据此弹观战选择层 */
const needSpectateChoice = computed(
  () => Boolean(game.snapshot) && isSpectator.value && !spectating.value
)

const TIMEOUT_OPTIONS = [
  { value: 0, label: '不限时' },
  { value: 10, label: '10 秒' },
  { value: 30, label: '30 秒' },
  { value: 60, label: '60 秒' },
  { value: 120, label: '120 秒' }
]

function seatIsTurn(seat: number | null | undefined): boolean {
  return seat !== null && seat !== undefined && game.turn === seat && !isWaiting.value
}

function countdownOf(seat: number | null | undefined): number | null {
  if (!seatIsTurn(seat)) return null
  return game.deadlineSeconds
}

function toggleReady(): void {
  game.toggleReady()
}

function startGame(): void {
  if (!canStart.value) return
  if (timeoutChoice.value > 0) {
    game.startGame({ enabled: true, seconds: timeoutChoice.value })
  } else {
    game.startGame({ enabled: false, seconds: 0 })
  }
}

function submitPlay(): void {
  if (!selected.value.length) return
  // 扣底阶段：与桌面一致，提交等同「扣底」（张数仍由服务端校验）
  if (game.legalBury.length) {
    if (game.bury(selected.value)) selected.value = []
    return
  }
  if (game.play(selected.value)) selected.value = []
}

function act(action: LegalAction): void {
  if (action.action === 'reveal') {
    const cardID = action.cards?.[0] || ''
    game.revealCard(cardID, action.mode === 'dim' ? 'dim' : 'bright')
    return
  }
  if (action.action === 'play') {
    game.play(action.cards || [])
    return
  }
  if (action.action === 'bury_bottom') {
    if (game.bury(action.cards || [])) selected.value = []
    return
  }
  if (action.action === 'reveal_trump' || action.action === 'counter_trump') {
    game.bid(action)
    return
  }
  game.send('game.action', {
    action: action.action,
    cards: action.cards || [],
    mode: action.mode ?? null
  })
}

function clearSelection(): void {
  selected.value = []
}

function nextRound(): void {
  resultOpen.value = false
  game.nextRound()
}

function endGame(): void {
  game.endGame()
}

function leaveRoom(): void {
  game.leaveRoom()
  void router.push({ name: 'lobby' })
}

function backToLobby(): void {
  game.leaveRoom()
  void router.push({ name: 'lobby' })
}

function followSeat(seat: number): void {
  spectateOpen.value = false
  game.followSeat(seat)
}

function pickSeat(seat: number): void {
  if (canPickSeat.value) game.takeSeat(seat)
  else followSeat(seat)
}

function cancelFollow(): void {
  game.followSeat(null)
}

async function copyCode(): Promise<void> {
  const code = game.room?.room_code || roomCode.value
  if (!code) return
  try {
    await navigator.clipboard.writeText(code)
  } catch {
    /* 复制失败不影响牌局 */
  }
}

function setSort(mode: SortMode): void {
  sortMode.value = mode
  clearOrganize()
}

function onSoundToggle(event: Event): void {
  setSoundEnabled((event.target as HTMLInputElement).checked)
}

function onVolumeInput(event: Event): void {
  setSoundVolume(Number((event.target as HTMLInputElement).value))
}

const handSortMode = computed<SortMode>(() =>
  sortMode.value === 'trump' && !game.trump ? 'rank' : sortMode.value
)

watch(sortMode, (value) => {
  localStorage.setItem(SORT_KEY, value)
})

watch(
  () => game.hand.join(','),
  () => {
    selected.value = selected.value.filter((card) => game.hand.includes(card))
  }
)

watch(
  () => [game.turn, game.phase, game.status] as const,
  () => {
    selected.value = []
  }
)

watch(
  () => [game.status, game.result?.round_no] as const,
  ([status]) => {
    if (status === 'settled' && game.result) resultOpen.value = true
    if (status === 'playing') resultOpen.value = false
  }
)

watch(
  () => spectating.value,
  (value) => {
    if (!value) spectateOpen.value = false
  }
)

/** 观战但还没选对象：进桌即弹一次选择层，关掉后内层矩形里仍有入口 */
watch(
  needSpectateChoice,
  (value) => {
    if (value) spectateOpen.value = true
  },
  { immediate: true }
)

watch(roomCode, (code) => {
  if (code) game.enterRoom(code)
})

onMounted(() => {
  if (roomCode.value) game.enterRoom(roomCode.value)
})

onBeforeUnmount(() => {
  game.leaveRoom()
  exitFullscreen()
})
</script>

<template>
  <div class="m-dvh m-table m-root flex flex-col overflow-hidden">
    <!-- 顶栏信息带：房名 · 邀请码 · 状态 · 局数 · 连接 · 聊天 · 更多 -->
    <header class="m-bar-top m-safe-t m-safe-x flex h-7 shrink-0 items-center gap-1.5 px-2 text-[11px]">
      <span class="min-w-0 truncate font-medium text-cream-100">{{ game.room?.room_name || '牌桌' }}</span>

      <button
        type="button"
        class="flex shrink-0 items-center gap-1 rounded-md border border-gold-400/30 bg-gold-400/10 px-1.5 py-0.5"
        title="点击复制邀请码"
        :aria-label="`邀请码 ${game.room?.room_code || ''}，点击复制`"
        @click="copyCode"
      >
        <span class="text-[9px] tracking-[0.1em] text-ink-300/60">码</span>
        <span class="font-num tracking-[0.12em] text-gold-300">{{ game.room?.room_code || roomCode }}</span>
      </button>

      <span
        class="shrink-0 rounded-full border px-1.5 py-0.5 text-[9px]"
        :class="
          game.status === 'playing'
            ? 'border-gold-400/55 bg-gold-400/12 text-gold-300'
            : game.status === 'closed' || game.status === 'finished'
              ? 'border-cream-100/15 bg-cream-100/5 text-ink-300/60'
              : 'border-jade-400/50 bg-jade-500/12 text-jade-400'
        "
      >
        {{ statusText }}
      </span>

      <span class="shrink-0 text-[10px] text-ink-300/55">
        第 <span class="font-num text-cream-100">{{ roundText }}</span> 局
      </span>

      <!-- 本局打几：牌桌抬头最醒目的大号金色徽标（掼蛋/升级(双扣)） -->
      <span
        v-if="isLevelFamily && levelDisplay !== '—'"
        class="m-level-badge inline-flex shrink-0 items-baseline gap-0.5 rounded-full border border-gold-400/70 bg-gold-400/15 px-1.5 py-0.5 leading-none shadow-[0_0_10px_rgba(214,170,90,0.2)]"
        :title="levelTitle"
        :aria-label="levelTitle"
      >
        <span class="text-[9px] tracking-[0.06em] text-cream-100/75">打</span>
        <span class="font-num text-[14px] font-bold text-gold-200">{{ levelDisplay }}</span>
      </span>

      <span
        class="ml-auto flex shrink-0 items-center gap-1 text-[10px]"
        :class="game.connected ? 'text-jade-400' : 'text-vermilion-400'"
        :title="game.connectionDetail || (game.connected ? '已连接' : '连接已断开')"
      >
        <Wifi v-if="game.connected" class="h-3 w-3" />
        <WifiOff v-else class="h-3 w-3" />
      </span>

      <button
        type="button"
        class="btn-ghost flex h-6 w-6 shrink-0 items-center justify-center rounded-md"
        :class="chatOpen ? 'ring-1 ring-gold-300' : ''"
        aria-label="聊天"
        @click="chatOpen = !chatOpen"
      >
        <MessageSquare class="h-3.5 w-3.5" />
      </button>
      <button
        type="button"
        class="btn-ghost flex h-6 w-6 shrink-0 items-center justify-center rounded-md"
        aria-label="更多"
        @click="moreOpen = true"
      >
        <MoreHorizontal class="h-3.5 w-3.5" />
      </button>
    </header>

    <!-- 观战条：独立一行 -->
    <div
      v-if="spectating"
      class="flex h-6 shrink-0 items-center justify-center gap-2 border-b border-gold-400/15 bg-gold-400/[0.06] px-2 text-[10px]"
    >
      <Eye class="h-3 w-3 shrink-0 text-gold-300" />
      <span class="min-w-0 truncate text-cream-100">观战：{{ spectateName }}</span>
      <span class="shrink-0 text-ink-300/70">{{ spectateCount }}/{{ spectateLimit }}</span>
      <button type="button" class="btn-ghost shrink-0 rounded px-1.5 py-0.5 text-[10px]" @click="spectateOpen = true">
        切换
      </button>
      <button type="button" class="shrink-0 rounded px-1.5 py-0.5 text-[10px] text-ink-300/70" @click="cancelFollow">
        取消
      </button>
    </div>

    <!-- 牌桌主体：左右 62px 竖条 + 对家横条 + 中央内层摊牌 -->
    <div class="flex min-h-0 flex-1 gap-1 px-1">
      <div class="w-[62px] shrink-0">
        <MobileSeatChip
          :seat="leftSeat"
          layout="side"
          :is-turn="seatIsTurn(leftSeat.seat)"
          :seconds-left="countdownOf(leftSeat.seat)"
          :is-dealer="dealerSeat === leftSeat.seat"
          :dealer-label="dealerLabel"
          :show-ready="isWaiting"
          :clickable="seatClickable"
          :pick-mode="seatPickMode"
          @pick="pickSeat(leftSeat.seat)"
        />
      </div>

      <div class="flex min-w-0 min-h-0 flex-1 flex-col gap-0.5">
        <div class="shrink-0">
          <MobileSeatChip
            :seat="topSeat"
            layout="bar"
            :is-turn="seatIsTurn(topSeat.seat)"
            :seconds-left="countdownOf(topSeat.seat)"
            :is-dealer="dealerSeat === topSeat.seat"
            :dealer-label="dealerLabel"
            :show-ready="isWaiting"
            :clickable="seatClickable"
            :pick-mode="seatPickMode"
            @pick="pickSeat(topSeat.seat)"
          />
        </div>

        <div class="relative flex min-w-0 min-h-0 flex-1 overflow-hidden rounded-xl border border-cream-100/[0.06] bg-felt-950/25">
          <ExposedZone
            :seats="game.seats"
            :look-seat="game.lookSeat"
            :exposed="game.exposed"
            :trick="game.trick"
            :last-trick="game.recentTrick"
            :turn="game.turn"
            :reveal="game.reveal"
            :tribute="game.tribute"
            :bottom-cards="bottomCards"
            :dealer-seat="bottomOwnerSeat"
            :card-width="44"
            :family="game.room?.rule_family_code || ''"
            layout="compact"
          />

          <BidPanel
            v-if="game.bidView?.open || (game.phase === 'bottom' && game.trumpDeclaration)"
            :bid="game.bidView"
            :submitted-seats="game.bidSubmittedSeats"
            :pending-seats="game.bidPendingSeats"
            :deadline-seconds="game.bidDeadlineSeconds"
            :seats="game.seats"
            :final="game.phase === 'bottom' ? game.trumpDeclaration : null"
            compact
          />

          <!-- 事件横幅 -->
          <div
            v-if="game.banner"
            class="m-banner pointer-events-none absolute left-1/2 top-1 z-10 max-w-[80%] truncate rounded-full border px-3 py-1 text-[11px]"
            :class="
              game.banner.kind === 'win'
                ? 'border-gold-400/60 bg-felt-950/90 text-gold-100'
                : game.banner.kind === 'warn'
                  ? 'border-vermilion-500/50 bg-felt-950/90 text-vermilion-400'
                  : 'border-gold-400/40 bg-felt-950/90 text-gold-100'
            "
          >
            {{ game.banner.text }}
          </div>

          <!-- 等待开局：内层矩形里的中央浮层 -->
          <div
            v-if="isWaiting"
            class="m-vscroll absolute inset-0 z-20 flex flex-col items-center justify-center gap-1.5 rounded-xl bg-felt-950/85 px-2 py-2 backdrop-blur-[1px]"
          >
            <p class="text-[11px] text-cream-100">
              等人齐了就开始 · {{ game.seatedCount }}/4 已入座
            </p>
            <div class="flex items-center gap-1.5">
              <button
                v-if="game.selfSeat !== null"
                type="button"
                class="m-press rounded-lg px-3 py-1.5 text-[12px] font-semibold"
                :class="myReady ? 'btn-ghost' : 'btn-gold'"
                @click="toggleReady"
              >
                <CheckCircle2 v-if="!myReady" class="mr-1 inline h-3 w-3" />
                {{ myReady ? '取消准备' : '我准备好了' }}
              </button>
              <button
                v-if="game.isHost"
                type="button"
                class="m-press btn-gold flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12px] font-semibold"
                :disabled="!canStart"
                @click="startGame"
              >
                <Play class="h-3.5 w-3.5" />
                {{ canStart ? '开始对局' : '等所有人准备' }}
              </button>
            </div>
            <label
              v-if="game.isHost"
              class="flex items-center gap-1.5 rounded-lg border border-cream-100/10 bg-felt-950/60 px-2 py-1 text-[10px] text-ink-300/85"
            >
              <Timer class="h-3 w-3 text-gold-300" />
              <span>限时</span>
              <select v-model.number="timeoutChoice" aria-label="本场出牌限时">
                <option v-for="option in TIMEOUT_OPTIONS" :key="option.value" :value="option.value">
                  {{ option.label }}
                </option>
              </select>
            </label>
            <p v-if="canPickSeat" class="text-[10px] text-gold-200">点击空座可换座位</p>
            <p v-if="isSpectator" class="text-[10px] text-ink-300/70">座位已满，你在观战</p>
          </div>

          <!-- 观战未选对象：给一个入口，选择层走底部抽屉 -->
          <div
            v-else-if="needSpectateChoice"
            class="absolute inset-0 z-20 flex flex-col items-center justify-center gap-2 rounded-xl bg-felt-950/85 px-3 text-center"
          >
            <p class="text-[11px] text-cream-100">你在观战，选一位玩家才能看到他的手牌</p>
            <button type="button" class="m-press btn-gold rounded-lg px-3 py-1.5 text-[12px]" @click="spectateOpen = true">
              选观战对象
            </button>
          </div>
        </div>
      </div>

      <div class="w-[62px] shrink-0">
        <MobileSeatChip
          :seat="rightSeat"
          layout="side"
          :is-turn="seatIsTurn(rightSeat.seat)"
          :seconds-left="countdownOf(rightSeat.seat)"
          :is-dealer="dealerSeat === rightSeat.seat"
          :dealer-label="dealerLabel"
          :show-ready="isWaiting"
          :clickable="seatClickable"
          :pick-mode="seatPickMode"
          @pick="pickSeat(rightSeat.seat)"
        />
      </div>
    </div>

    <!-- 自己：内联小条 + 手牌（48px 竖列叠放，不横向滚动） -->
    <div class="shrink-0 px-1">
      <div class="m-self-bar flex items-center gap-2">
        <div class="relative shrink-0">
          <span
            class="m-self-avatar flex h-6 w-6 items-center justify-center rounded-full bg-gold-400/20 text-[10px] font-semibold text-gold-100"
            :class="seatIsTurn(anchorSeat) ? 'animate-breathe' : ''"
          >
            {{ selfInitial }}
          </span>
          <span
            v-if="dealerSeat === anchorSeat"
            class="absolute -right-1 -top-1 flex h-3.5 w-3.5 items-center justify-center rounded-full bg-gold-400 text-[8px] font-bold text-felt-950"
            :title="dealerLabel"
          >
            {{ dealerLabel }}
          </span>
        </div>
        <span class="max-w-[88px] shrink-0 truncate text-[11px] text-cream-100">
          {{ selfName }}
          <span v-if="game.selfSeat === anchorSeat && isGroupOwner" class="text-[9px] text-gold-400/80">群主</span>
          <span v-if="selfRankLabel" class="m-seat-badge m-seat-badge-rank">
            已出完·{{ selfRankLabel }}
          </span>
        </span>
        <span v-if="isSpectator" class="shrink-0 text-[9px] text-gold-400/70">只读</span>
        <span class="shrink-0 font-num text-[11px]" :class="selfTotal >= 0 ? 'text-jade-400' : 'text-vermilion-400'">
          {{ selfTotal > 0 ? '+' : '' }}{{ selfTotal }}
          <span v-if="selfRound !== 0" class="text-ink-300/60">
            （{{ selfRound > 0 ? '+' : '' }}{{ selfRound }}）
          </span>
        </span>
        <span v-if="brightCount > 0" class="shrink-0 text-[9px] text-gold-300">明 {{ brightCount }}</span>
        <span v-if="dimCount > 0" class="shrink-0 text-[9px] text-amber-400">暗 {{ dimCount }}</span>
        <span v-if="!game.connected" class="flex shrink-0 items-center gap-1 text-[10px] text-vermilion-400">
          <WifiOff class="h-3 w-3" />
          {{ game.connectionDetail || '重连中' }}
        </span>
        <span class="ml-auto shrink-0 text-[10px] text-ink-300/55">手牌 {{ game.hand.length }} 张</span>
        <button
          type="button"
          class="sort-chip organize-btn m-organize-btn shrink-0"
          :class="organizeActive ? 'sort-chip-on' : ''"
          :aria-pressed="organizeActive"
          :disabled="organizeCandidates.length === 0"
          :aria-label="organizeTitle"
          :title="organizeTitle"
          @click="cycleOrganize"
        >
          {{ organizeLabel }}
        </button>
      </div>

      <div class="flex w-full items-end justify-center">
        <!-- HandCards 根节点自身没有 min-w-0：包一层可收缩容器，整手牌才能
             在列间压缩/折行而不撑出屏幕（05 §4.5.4 手牌不压缩，不横向滚动）。 -->
        <div class="min-w-0 flex-1">
          <HandCards
            v-if="!isWaiting && !needSpectateChoice"
            :cards="game.hand"
            :sort-mode="handSortMode"
            :selected="selected"
            :bright-cards="game.brightCards"
            :dim-cards="game.dimCards"
            :playable="playable"
            :interactive="!isSpectator && (game.phase !== 'play' || canInteract)"
            :dealing="game.dealing"
            :deal-token="game.dealToken"
            :trump="game.trump"
            :wild="game.wild"
            :score-chips="isGongzhu"
            :show-header="false"
            :card-width="48"
            :empty-text="emptyHandText"
            :organize-candidate="organizeCandidate"
            @update:sort-mode="setSort"
            @update:selected="selected = $event"
            @submit="submitPlay"
          />
          <p v-else-if="needSpectateChoice" class="py-4 text-center text-[11px] text-ink-300/55">
            选一位家人才看得到手牌
          </p>
          <p v-else class="py-4 text-center text-[11px] text-ink-300/55">等待开局</p>
        </div>
      </div>
    </div>

    <!-- 动作槽：独立槽位，不覆盖手牌 -->
    <div class="m-action-slot m-bar-bottom m-safe-b m-safe-x shrink-0 px-1 pb-1">
      <ActionBar
        v-if="!isSpectator && !isWaiting"
        :legal="game.legal"
        :selected="selected"
        :connected="game.connected"
        :interactive="canInteract"
        :phase="game.phase"
        :dealing="game.dealing"
        :is-spectator="isSpectator"
        :bid-submitted="game.myBidSubmitted"
        :reason="game.actionError"
        :connection-detail="game.connectionDetail"
        :waiting-for="game.turnName"
        :relay="game.relaySeat !== null"
        @act="act"
        @submit="submitPlay"
        @clear="clearSelection"
      />
      <p v-else class="py-2 text-center text-[11px] text-ink-300/60">
        <Loader2 v-if="isWaiting" class="mr-1 inline h-3 w-3 animate-spin" />
        {{ isWaiting ? '等待开局' : '观战中，不能操作牌局' }}
      </p>
    </div>

    <!-- 聊天：复用桌面右侧抽屉（05 §4.8） -->
    <ChatDrawer
      :messages="game.chat"
      :connected="game.connected"
      :self-login-id="auth.loginId"
      :open="chatOpen"
      @close="chatOpen = false"
      @send="game.sendChat"
    />

    <!-- 更多：邀请码 / 牌序 / 音效 / 收桌 / 离开 -->
    <MobileSheet :open="moreOpen" title="牌桌设置" @close="moreOpen = false">
      <div class="mt-1 space-y-3">
        <div class="m-card-flat flex items-center gap-3 px-3.5 py-3">
          <div class="min-w-0 flex-1">
            <p class="text-[10px] tracking-[0.16em] text-ink-300/55">邀请码</p>
            <p class="font-num text-[18px] tracking-[0.18em] text-gold-300">{{ game.room?.room_code || roomCode }}</p>
            <p class="mt-0.5 truncate text-[11px] text-ink-300/60">
              {{ game.room?.rule_family_name || game.room?.rule_family_code }} ·
              {{ game.room?.rule_name || '模板已冻结' }}
            </p>
          </div>
          <button type="button" class="m-press btn-ghost shrink-0 rounded-lg px-2.5 py-1.5 text-[11px]" @click="copyCode">
            复制
          </button>
        </div>

        <div class="m-card-flat px-3.5 py-3">
          <p class="text-[11px] text-ink-300/70">手牌排序</p>
          <div class="mt-1.5 flex items-center gap-1.5">
            <button
              v-if="game.trump"
              type="button"
              class="sort-chip"
              :class="handSortMode === 'trump' ? 'sort-chip-on' : ''"
              @click="setSort('trump')"
            >
              主牌
            </button>
            <button
              type="button"
              class="sort-chip"
              :class="handSortMode === 'rank' ? 'sort-chip-on' : ''"
              @click="setSort('rank')"
            >
              点数
            </button>
            <button
              type="button"
              class="sort-chip"
              :class="handSortMode === 'suit' ? 'sort-chip-on' : ''"
              @click="setSort('suit')"
            >
              花色
            </button>
          </div>
        </div>

        <div class="m-card-flat px-3.5 py-3">
          <div class="flex items-center justify-between gap-2">
            <p class="flex items-center gap-1.5 text-[12px] text-cream-100">
              <VolumeX v-if="!soundPrefs.enabled || soundPrefs.volume === 0" class="h-3.5 w-3.5 text-gold-300" />
              <Volume2 v-else class="h-3.5 w-3.5 text-gold-300" />
              音效
            </p>
            <label class="flex items-center gap-1.5 text-[11px] text-ink-300">
              总开关
              <input
                type="checkbox"
                class="h-4 w-4 accent-gold-400"
                :checked="soundPrefs.enabled"
                aria-label="音效总开关"
                @change="onSoundToggle"
              />
            </label>
          </div>
          <div class="mt-2 flex items-center gap-2">
            <input
              type="range"
              class="min-w-0 flex-1 accent-gold-400"
              min="0"
              max="100"
              step="5"
              :value="soundPrefs.volume"
              aria-label="音效音量，0 到 100，步进 5"
              @input="onVolumeInput"
            />
            <span class="w-8 shrink-0 text-right font-num text-[11px] text-gold-300">{{ soundPrefs.volume }}</span>
            <button
              type="button"
              class="btn-ghost shrink-0 rounded-lg px-2 py-1 text-[11px]"
              aria-label="试听出牌音效"
              @click="previewSound('play')"
            >
              试听
            </button>
          </div>
          <p class="mt-1.5 text-[10px] leading-snug text-ink-300/50">音效只是提示，状态仍以文字与角标为准。</p>
        </div>

        <button
          v-if="isSpectator"
          type="button"
          class="m-press btn-ghost flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl text-[13px]"
          @click="moreOpen = false; spectateOpen = true"
        >
          <Eye class="h-4 w-4" />
          切换观战对象
        </button>

        <button
          v-if="canEndGame"
          type="button"
          class="m-press btn-danger-ghost flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl text-[13px]"
          @click="moreOpen = false; endGame()"
        >
          <Power class="h-4 w-4" />
          结束本场并关桌
        </button>

        <button
          type="button"
          class="m-press btn-ghost flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl text-[13px]"
          @click="moreOpen = false; leaveRoom()"
        >
          离开牌桌
        </button>
      </div>
    </MobileSheet>

    <!-- 观战对象选择 -->
    <MobileSheet
      :open="spectateOpen"
      title="选择观战对象"
      subtitle="只能看到被关注那一位的手牌；不选也能看公共牌面"
      @close="spectateOpen = false"
    >
      <SpectatePanel
        class="mt-1"
        :seats="game.seats"
        :target-login-id="game.spectate?.target_login_id || null"
        :limit="spectateLimit"
        :connected="game.connected"
        @select="followSeat"
        @cancel="cancelFollow"
      />
    </MobileSheet>

    <!-- 本局结算 -->
    <ResultModal
      :open="showResult"
      :result="game.result"
      :match="game.match"
      :seats="game.seats"
      :family-name="game.room?.rule_family_name || ''"
      :family-code="game.room?.rule_family_code || ''"
      :is-host="game.isHost"
      :aborted="game.aborted"
      @close="resultOpen = false"
      @next="nextRound"
      @lobby="backToLobby"
    />

    <button
      v-if="game.status === 'settled' && game.result && !showResult && !game.gameOverVisible"
      type="button"
      class="m-press fixed bottom-[76px] left-1/2 z-30 flex -translate-x-1/2 items-center gap-1 rounded-full border border-gold-400/45 bg-felt-950/92 px-3 py-1.5 text-[11px] text-gold-200"
      @click="resultOpen = true"
    >
      <ClipboardList class="h-3.5 w-3.5" />
      本局已结算 · 查看结算
    </button>

    <!-- 整场结束 -->
    <GameOverOverlay
      :open="showGameOver"
      :scores="game.gameOverScores"
      :aborted="game.aborted"
      :reason="game.finished?.reason || game.match?.end_reason || null"
      :family-name="game.room?.rule_family_name || ''"
      :room-closed="game.roomClosed"
      :level-mode="isLevelFamily"
      @lobby="backToLobby"
    />

    <!-- 房间已关闭 / 不存在 -->
    <div v-if="showRoomGone" class="fixed inset-0 z-50 flex items-center justify-center bg-felt-950/88 px-4">
      <div class="glass w-full max-w-sm rounded-2xl px-4 py-5 text-center">
        <p class="text-[10px] tracking-[0.3em] text-gold-400/70">ROOM CLOSED</p>
        <h2 class="mt-1 text-lg font-semibold text-cream-100">
          {{ game.roomGone ? '房间不存在或已关闭' : '房间已关闭' }}
        </h2>
        <p class="mt-1 text-[12px] leading-relaxed text-ink-300/65">
          {{ game.terminalError || '这桌已经结束了，回大厅再开一桌吧。' }}
        </p>
        <button
          type="button"
          class="m-press btn-gold mt-3 flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl text-sm font-semibold"
          @click="backToLobby"
        >
          <Home class="h-4 w-4" />
          回到大厅
        </button>
      </div>
    </div>

    <LandscapeGate />
  </div>
</template>
