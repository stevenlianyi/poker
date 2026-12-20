<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { CheckCircle2, ClipboardList, Eye, Home, MessageSquare, Play, RefreshCw, Timer } from 'lucide-vue-next'

import ActionBar from '../components/table/ActionBar.vue'
import BidPanel from '../components/table/BidPanel.vue'
import ChatDrawer from '../components/table/ChatDrawer.vue'
import ExposedZone from '../components/table/ExposedZone.vue'
import GameOverOverlay from '../components/table/GameOverOverlay.vue'
import HandCards from '../components/table/HandCards.vue'
import ResultModal from '../components/table/ResultModal.vue'
import ScoreBoard from '../components/table/ScoreBoard.vue'
import SeatBox from '../components/table/SeatBox.vue'
import SpectatePanel from '../components/table/SpectatePanel.vue'
import TableChips from '../components/table/TableChips.vue'
import TrickArea from '../components/table/TrickArea.vue'
import { useAuthStore } from '../stores/auth'
import { useGameStore } from '../stores/game'
import { useHandOrganize } from '../composables/useHandOrganize'
import type { LegalAction } from '../types'
import type { HandSortMode } from '../utils/cards'
import { finishedRankLabel } from '../utils/cards'

/**
 * 牌桌（05 §4.5.1，参照 majiang）：一屏一张桌。
 *
 * 单行顶栏 → 观战条（仅观战）→ 毡面（对家牌位 + 族信息胶囊 / 左右牌位 + 内层出牌矩形 /
 * 自己内联小条 + 底部居中手牌）→ 浮层动作条 → 浮层聊天。
 * 所有可操作项都来自服务端快照/事件：`legal`、`turn`、`phase`、`deadline`、`spectate`；
 * 前端只负责摆放与展示，不计算合法性、大小与得分。
 */
const props = defineProps<{ code: string }>()

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const game = useGameStore()

const SORT_KEY = 'pk_card_sort'
type SortMode = HandSortMode

/** 兼容旧 localStorage：只认三个合法值；null 表示用户未显式选过排序 */
function readSortMode(): SortMode | null {
  const stored = localStorage.getItem(SORT_KEY)
  return stored === 'suit' || stored === 'trump' ? stored : stored === 'rank' ? 'rank' : null
}

const roomCode = computed(() => String(route.params.code || props.code || ''))
const sortMode = ref<SortMode | null>(readSortMode())
const selected = ref<string[]>([])
const chatOpen = ref(false)
const resultOpen = ref(false)
const spectatePickerOpen = ref(false)
const timeoutChoice = ref(0)
const tableEl = ref<HTMLElement | null>(null)
const selfBarEl = ref<HTMLElement | null>(null)
const handRowEl = ref<HTMLElement | null>(null)
const actionBarRef = ref<InstanceType<typeof ActionBar> | null>(null)

const isGongzhu = computed(() => game.room?.rule_family_code === 'gongzhu')
const isShuangkou = computed(() => game.room?.rule_family_code === 'shuangkou')
const isGuandan = computed(() => game.room?.rule_family_code === 'guandan')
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
/** 升级制玩法族（升级/掼蛋）：名次按级别，不按累计分 */
const isLevelFamily = computed(() => isShuangkou.value || isGuandan.value)
/** 庄家：拱猪/掼蛋是首引位，升级(双扣) 是服务端定的庄家座位 */
const dealerSeat = computed(() => {
  if (isShuangkou.value) return game.dealerSeat
  // 掼蛋首引由贡牌结果决定，服务端在 `tribute.first_lead` 里给
  if (isGuandan.value) return game.firstLeadSeat ?? game.tribute?.first_lead ?? null
  return game.firstLeadSeat
})
const dealerLabel = computed(() => (isGongzhu.value || isGuandan.value ? '引' : '庄'))
/** 视角座位：在座本人 / 观战目标（观战以被关注者为底边本家，05 §4.5.1） */
const anchorSeat = computed(() => game.lookSeat ?? 0)
const topSeat = computed(() => game.seats[(anchorSeat.value + 2) % 4])
const rightSeat = computed(() => game.seats[(anchorSeat.value + 1) % 4])
const leftSeat = computed(() => game.seats[(anchorSeat.value + 3) % 4])
const selfSeatView = computed(() => game.seats[anchorSeat.value])
const isWaiting = computed(() => game.status === 'waiting')
const isSpectator = computed(() => game.isSpectator)
const canPickSeat = computed(() => game.canPickSeat)
const spectating = computed(() => isSpectator.value && Boolean(game.spectate))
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
const startHint = computed(() => {
  if (!game.isHost) return '等待房主开始'
  if (game.seatedCount < 4) return `还差 ${4 - game.seatedCount} 人入座`
  if (!game.everyoneReady) return '还有人没有准备'
  return '4 人已就位，可以开始'
})
const canInteract = computed(() => {
  if (!game.connected || game.dealing) return false
  // 亮主竞拍：四家同时可提交，不看单座位 turn（BID 阶段 turn=null）
  if (game.phase === 'bid') return game.canBid
  return game.isMyTurn
})
/** 轮到本人且本墩由本人领出时在名字下方持续提示；拱猪首引可出任意牌 */
const leadHint = computed(() => {
  if (!game.isMyTurn || game.phase !== 'play' || game.subPhase !== 'lead') return ''
  if (game.relaySeat !== null) return '轮到你接风领出 · 本轮先出'
  return isGongzhu.value ? '轮到你领出 · 可出任意牌' : '轮到你领出 · 本轮先出'
})
const playable = computed(() => [...game.playableCards])
const isGroupOwner = computed(() => game.viewer.member_role === 'OWNER')
const showConnectionBanner = computed(
  () => !game.connected && !game.roomClosed && !game.roomGone && Boolean(game.connectionDetail)
)
const showResult = computed(
  () => resultOpen.value && Boolean(game.result) && !game.gameOverVisible
)
const showGameOver = computed(() => game.gameOverVisible && !game.roomGone)
const toastKindClass = computed(() => {
  switch (game.banner?.kind) {
    case 'win':
      return 'room-toast-win'
    case 'warn':
      return 'room-toast-warn'
    case 'action':
      return 'room-toast-action'
    default:
      return ''
  }
})

/** 上一墩赢家：事件 `lastTrick` 优先，缺失用快照 `last_trick`（赢家仍只认 `winner_seat`） */
const lastTrickWinner = computed(() => game.recentTrick?.winner_seat ?? null)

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

/** 自己（或观战目标）的内联小条：昵称、累计分、本局分、明暗张数 */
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
const showSortChips = computed(() => Boolean(game.trump))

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
  // 扣底阶段：Enter 等同「扣底」（张数仍由服务端校验）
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
  // 升级(双扣)：扣底按钮已把选中的牌带上，服务端仍会自己校验张数与归属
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
  spectatePickerOpen.value = false
  game.followSeat(seat)
}

function pickSeat(seat: number): void {
  if (canPickSeat.value) game.takeSeat(seat)
  else followSeat(seat)
}

function cancelFollow(): void {
  game.followSeat(null)
}

/**
 * 手牌实际排序：
 * - 拱猪牌桌且用户未显式选过排序时默认花色，默认值不写 localStorage；
 * - 拱猪/掼蛋没有 `trump` 段，不提供「主牌」档；
 * - 其他玩法未显式选择时仍为点数，与旧行为一致。
 */
const handSortMode = computed<SortMode>(() => {
  if (sortMode.value === null) return isGongzhu.value ? 'suit' : 'rank'
  if (sortMode.value === 'trump' && !game.trump) return 'rank'
  return sortMode.value
})

/** 点排序按钮 = 退出整理并切到该排序；排序档仍持久化，整理态不持久化 */
function setSortMode(mode: SortMode): void {
  sortMode.value = mode
  clearOrganize()
}

watch(sortMode, (value) => {
  if (value !== null) localStorage.setItem(SORT_KEY, value)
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
    if (!value) spectatePickerOpen.value = false
  }
)

watch(roomCode, (code) => {
  if (code) game.enterRoom(code)
})

/**
 * 动作条浮层底距（05 §4.5.1 / §4.5.4）：手牌竖列叠放后高度随列内张数变化，
 * 按「自家小条上缘到牌桌容器下缘」实测，再加 10px 间隙，动作条绝不遮手牌/自家小条。
 */
function updateActionFloatBottom(): void {
  const table = tableEl.value
  const selfBar = selfBarEl.value
  if (!table || !selfBar) return
  const tableRect = table.getBoundingClientRect()
  const selfRect = selfBar.getBoundingClientRect()
  if (tableRect.height <= 0) return
  const bottom = Math.max(0, tableRect.bottom - selfRect.top) + 10
  table.style.setProperty('--action-float-bottom', `${Math.ceil(bottom)}px`)
  // 摊牌区底部为动作条浮层留位（05 §4.5.5，U4）：动作条按钮多到换行时
  // 也要保住「我的收获」行/他家分牌行不被压住，按实测高度写入。
  const barEl = actionBarRef.value?.$el
  const barHeight =
    barEl instanceof HTMLElement ? barEl.getBoundingClientRect().height : 0
  const minPad = window.innerWidth < 768 ? 60 : 72
  const exposedPad = Math.max(minPad, Math.ceil(barHeight + 12))
  table.style.setProperty('--exposed-bottom-pad', `${exposedPad}px`)
}

let actionObserver: ResizeObserver | null = null
let actionBarObserver: ResizeObserver | null = null

function observeActionBar(): void {
  if (typeof ResizeObserver === 'undefined') return
  const barEl = actionBarRef.value?.$el
  if (!(barEl instanceof HTMLElement)) return
  actionBarObserver?.disconnect()
  actionBarObserver = new ResizeObserver(updateActionFloatBottom)
  actionBarObserver.observe(barEl)
}

onMounted(() => {
  if (roomCode.value) game.enterRoom(roomCode.value)
  updateActionFloatBottom()
  window.addEventListener('resize', updateActionFloatBottom, { passive: true })
  if (typeof ResizeObserver !== 'undefined') {
    actionObserver = new ResizeObserver(updateActionFloatBottom)
    if (tableEl.value) actionObserver.observe(tableEl.value)
    if (selfBarEl.value) actionObserver.observe(selfBarEl.value)
    if (handRowEl.value) actionObserver.observe(handRowEl.value)
  }
  observeActionBar()
})

watch(
  actionBarRef,
  () => {
    observeActionBar()
    updateActionFloatBottom()
  },
  { flush: 'post' }
)

onBeforeUnmount(() => {
  window.removeEventListener('resize', updateActionFloatBottom)
  actionObserver?.disconnect()
  actionObserver = null
  actionBarObserver?.disconnect()
  actionBarObserver = null
  game.leaveRoom()
})
</script>

<template>
  <div class="room-page">
    <ScoreBoard
      :room="game.room"
      :status="game.status"
      :connected="game.connected"
      :connection-detail="game.connectionDetail"
      :seats="game.seats"
      :first-lead-seat="game.firstLeadSeat"
      :deck-count="game.deckCount"
      :round-no="game.roundNo"
      :match="game.match"
      :viewer="game.viewer"
      :chat-open="chatOpen"
      @leave="leaveRoom"
      @end="endGame"
      @toggle-chat="chatOpen = !chatOpen"
    />

    <!-- 观战条：独立一行，不叠在毡面上（05 §4.5.1） -->
    <div v-if="spectating" class="spectate-bar" role="status">
      <Eye class="h-3.5 w-3.5 shrink-0 text-gold-300" />
      <span class="min-w-0 truncate text-cream-100">正在观战：{{ spectateName }}</span>
      <span class="shrink-0 text-ink-300/70">{{ spectateCount }}/{{ spectateLimit }}</span>
      <button type="button" class="btn-ghost shrink-0 rounded px-2 py-0.5 text-[11px]" @click="spectatePickerOpen = true">
        切换
      </button>
      <button type="button" class="shrink-0 rounded px-2 py-0.5 text-[11px] text-ink-300/70" @click="cancelFollow">
        取消跟随
      </button>
    </div>

    <section ref="tableEl" class="room-table" aria-label="牌桌">
      <p v-if="showConnectionBanner" class="room-banner room-banner-warn absolute left-1/2 top-2 z-40 -translate-x-1/2" role="status">
        <RefreshCw class="h-3.5 w-3.5 animate-spin" />
        {{ game.connectionDetail }}
      </p>

      <div class="felt-panel">
        <!-- 顶带：族信息胶囊贴右上留白带，对家牌位居中 -->
        <div class="felt-top">
          <div aria-hidden="true" />
          <div class="felt-top-center">
            <SeatBox
              :seat="topSeat"
              position="top"
              :is-turn="seatIsTurn(topSeat.seat)"
              :seconds-left="countdownOf(topSeat.seat)"
              :is-dealer="dealerSeat === topSeat.seat"
              :dealer-label="dealerLabel"
              :clickable="seatClickable"
              :pick-mode="seatPickMode"
              @pick="pickSeat(topSeat.seat)"
            />
          </div>
          <div class="felt-top-chips">
            <TableChips
              :family="game.room?.rule_family_code || ''"
              :seats="game.seats"
              :trump="game.trump"
              :score="game.scoreView"
              :wild="game.wild"
              :tribute="game.tribute"
              :match="game.match"
            />
          </div>
        </div>

        <!-- 中部：左右留白带 + 内层出牌矩形（牌河文字条 + 四方位摊牌区） -->
        <div class="felt-mid">
          <div class="felt-side">
            <SeatBox
              :seat="leftSeat"
              position="left"
              :is-turn="seatIsTurn(leftSeat.seat)"
              :seconds-left="countdownOf(leftSeat.seat)"
              :is-dealer="dealerSeat === leftSeat.seat"
              :dealer-label="dealerLabel"
              :clickable="seatClickable"
              :pick-mode="seatPickMode"
              @pick="pickSeat(leftSeat.seat)"
            />
          </div>

          <div class="felt-center">
            <TrickArea
              :trick="game.trick"
              :last-trick="game.recentTrick"
              :relay-seat="game.relaySeat"
              :seats="game.seats"
              :turn="game.turn"
              :phase="game.phase"
              :status="game.status"
              :reveal="game.reveal"
              :last-trick-winner="lastTrickWinner"
            />
            <div class="felt-inner">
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
                :family="game.room?.rule_family_code || ''"
              />

              <BidPanel
                v-if="game.bidView?.open || (game.phase === 'bottom' && game.trumpDeclaration)"
                :bid="game.bidView"
                :submitted-seats="game.bidSubmittedSeats"
                :pending-seats="game.bidPendingSeats"
                :deadline-seconds="game.bidDeadlineSeconds"
                :seats="game.seats"
                :final="game.phase === 'bottom' ? game.trumpDeclaration : null"
              />

              <!-- 等待开局：内层矩形里的中央浮层（05 §4.5.3） -->
              <div v-if="isWaiting" class="felt-waiting">
                <div
                  class="pointer-events-auto flex max-w-[min(92%,440px)] flex-col items-center gap-2 rounded-2xl border border-gold-400/30 bg-felt-950/90 px-4 py-3 text-center shadow-table backdrop-blur-md animate-riseIn"
                >
                  <p class="text-[13px] font-medium text-cream-100">
                    等待开始 · 已准备 {{ game.seats.filter((item) => item.ready).length }}/4
                  </p>
                  <p class="text-[11px] text-ink-300/70">{{ startHint }}</p>
                  <p
                    v-if="canPickSeat"
                    class="rounded-full border border-gold-400/60 bg-gold-400/15 px-3 py-0.5 text-[13px] font-semibold text-gold-100"
                  >
                    点击空座可换座位
                  </p>

                  <div class="flex flex-wrap items-center justify-center gap-2">
                    <button
                      v-if="game.selfSeat !== null"
                      type="button"
                      class="flex items-center gap-1.5 rounded-xl px-4 py-2 text-[13px] font-semibold"
                      :class="myReady ? 'btn-ghost' : 'btn-gold'"
                      :title="myReady ? '点击取消准备' : '点击准备，准备后等待房主开局'"
                      @click="toggleReady"
                    >
                      <CheckCircle2 class="h-4 w-4" :class="myReady ? 'text-jade-400' : ''" />
                      {{ myReady ? '已准备 · 取消' : '我准备好了' }}
                    </button>

                    <label
                      v-if="game.isHost"
                      class="flex items-center gap-1.5 rounded-lg border border-cream-100/12 bg-felt-950/60 px-2.5 py-1.5 text-[11px] text-ink-300/85"
                    >
                      <Timer class="h-3.5 w-3.5 shrink-0 text-gold-300" />
                      <span class="whitespace-nowrap">限时</span>
                      <select v-model.number="timeoutChoice" class="waiting-select" aria-label="本场出牌限时">
                        <option v-for="option in TIMEOUT_OPTIONS" :key="option.value" :value="option.value">
                          {{ option.label }}
                        </option>
                      </select>
                    </label>

                    <button
                      v-if="game.isHost"
                      type="button"
                      class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-[13px] font-semibold"
                      :disabled="!canStart"
                      :title="startHint"
                      @click="startGame"
                    >
                      <Play class="h-4 w-4" />
                      开始对局
                    </button>
                  </div>
                </div>
              </div>

              <!-- 观战未选目标：选择层（05 §4.5.3） -->
              <div v-else-if="isSpectator && !spectating" class="felt-waiting">
                <SpectatePanel
                  class="pointer-events-auto w-full max-w-lg"
                  :seats="game.seats"
                  :target-login-id="game.spectate?.target_login_id || null"
                  :limit="spectateLimit"
                  :connected="game.connected"
                  @select="followSeat"
                  @cancel="cancelFollow"
                />
              </div>
            </div>
          </div>

          <div class="felt-side justify-end">
            <SeatBox
              :seat="rightSeat"
              position="right"
              :is-turn="seatIsTurn(rightSeat.seat)"
              :seconds-left="countdownOf(rightSeat.seat)"
              :is-dealer="dealerSeat === rightSeat.seat"
              :dealer-label="dealerLabel"
              :clickable="seatClickable"
              :pick-mode="seatPickMode"
              @pick="pickSeat(rightSeat.seat)"
            />
          </div>
        </div>

        <!-- 自己：内联小条（头像 + 昵称 + 累计分/本局分），右侧放排序 chip 与明暗张数 -->
        <div ref="selfBarEl" class="self-bar">
          <div class="flex min-w-0 items-center gap-2">
            <span
              class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold"
              :class="seatIsTurn(anchorSeat) ? 'bg-gold-400/35 text-gold-100 animate-breathe' : 'bg-gold-400/20 text-gold-100'"
            >
              {{ selfInitial }}
            </span>
            <div class="min-w-0 leading-tight">
              <p class="flex items-center gap-1.5 text-[11px] text-cream-100">
                <span class="truncate">{{ selfName }}</span>
                <span v-if="dealerSeat === anchorSeat" class="seat-badge seat-badge-dealer">{{ dealerLabel }}</span>
                <span v-if="game.selfSeat === anchorSeat && isGroupOwner" class="seat-badge badge-group">群主</span>
                <span
                  v-if="selfRankLabel"
                  class="seat-badge seat-badge-rank"
                  :title="`已出完，本局名次：${selfRankLabel}`"
                >
                  已出完 · {{ selfRankLabel }}
                </span>
                <span v-if="isSpectator" class="text-[10px] text-gold-400/70">只读</span>
              </p>
              <p v-if="leadHint" class="mt-0.5 flex items-center gap-1 text-[10px] font-medium text-gold-300">
                <span class="inline-block h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-gold-300"></span>
                {{ leadHint }}
              </p>
              <p class="font-num text-[10px]">
                <span :class="selfTotal >= 0 ? 'text-jade-400' : 'text-vermilion-400'">
                  累计 {{ selfTotal > 0 ? '+' : '' }}{{ selfTotal }}
                </span>
                <span v-if="selfRound !== 0" class="ml-1.5 text-ink-300/60">
                  本局 {{ selfRound > 0 ? '+' : '' }}{{ selfRound }}
                </span>
                <span class="ml-1.5 text-ink-300/50">手牌 {{ game.hand.length }} 张</span>
              </p>
            </div>
          </div>

          <div class="flex shrink-0 items-center gap-1">
            <span v-if="brightCount > 0" class="table-chip">
              <span class="table-chip-label">明</span><span class="table-chip-value text-gold-300">{{ brightCount }}</span>
            </span>
            <span v-if="dimCount > 0" class="table-chip">
              <span class="table-chip-label">暗</span><span class="table-chip-value text-amber-400">{{ dimCount }}</span>
            </span>
            <button
              v-if="showSortChips"
              type="button"
              class="sort-chip"
              :class="handSortMode === 'trump' ? 'sort-chip-on' : ''"
              :aria-pressed="handSortMode === 'trump'"
              title="主牌归拢在最左，组内主花色靠左"
              @click="setSortMode('trump')"
            >
              主牌
            </button>
            <button
              type="button"
              class="sort-chip"
              :class="handSortMode === 'rank' ? 'sort-chip-on' : ''"
              :aria-pressed="handSortMode === 'rank'"
              @click="setSortMode('rank')"
            >
              点数
            </button>
            <button
              type="button"
              class="sort-chip"
              :class="handSortMode === 'suit' ? 'sort-chip-on' : ''"
              :aria-pressed="handSortMode === 'suit'"
              @click="setSortMode('suit')"
            >
              花色
            </button>
            <button
              type="button"
              class="sort-chip organize-btn"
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
        </div>

        <!-- 手牌：毡面底部居中一行 -->
        <div ref="handRowEl" class="hand-row">
          <HandCards
            v-if="!isWaiting && !(isSpectator && !spectating)"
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
            :empty-text="emptyHandText"
            :organize-candidate="organizeCandidate"
            @update:sort-mode="setSortMode"
            @update:selected="selected = $event"
            @submit="submitPlay"
          />
          <p v-else-if="!isWaiting" class="pb-4 text-[12px] text-ink-300/55">
            观战中，还没选观战对象
          </p>
        </div>
      </div>

      <!-- 动作条：浮层，不占布局高度 -->
      <div v-if="!isSpectator && !isWaiting" class="action-float">
        <ActionBar
          ref="actionBarRef"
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
      </div>
    </section>

    <!-- 聊天：右侧浮层抽屉（05 §4.8），开关前后毡面宽度不变 -->
    <ChatDrawer
      :messages="game.chat"
      :connected="game.connected"
      :self-login-id="auth.loginId"
      :open="chatOpen"
      @close="chatOpen = false"
      @send="game.sendChat"
    />

    <!-- 观战「切换」浮层 -->
    <div v-if="spectatePickerOpen" class="chat-overlay" @click.self="spectatePickerOpen = false">
      <div class="flex w-full max-w-lg items-center justify-center p-4">
        <SpectatePanel
          class="w-full"
          :seats="game.seats"
          :target-login-id="game.spectate?.target_login_id || null"
          :limit="spectateLimit"
          :connected="game.connected"
          @select="followSeat"
          @cancel="spectatePickerOpen = false"
        />
      </div>
    </div>

    <!-- 本局结算浮层 -->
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
      class="room-reopen-result"
      @click="resultOpen = true"
    >
      <ClipboardList class="h-3.5 w-3.5" />
      本局已结算 · 查看结算
    </button>

    <!-- 整场结束 / 房间已关闭 -->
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

    <div v-if="(game.roomGone || game.roomClosed) && !showGameOver" class="room-gone">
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
          class="btn-gold mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold"
          @click="backToLobby"
        >
          <Home class="h-4 w-4" />
          回到大厅
        </button>
      </div>
    </div>

    <!-- 播报 -->
    <transition name="room-toast">
      <div v-if="game.banner" class="room-toast" :class="toastKindClass" role="status">
        <MessageSquare class="h-3.5 w-3.5 shrink-0" />
        <span class="min-w-0">{{ game.banner.text }}</span>
      </div>
    </transition>
  </div>
</template>
