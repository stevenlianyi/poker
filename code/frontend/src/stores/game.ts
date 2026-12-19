import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  closeSocket,
  openSocket,
  sendMessage,
  setMessageHandler,
  setOpenHandler,
  setStatusHandler,
  setTerminalHandler
} from '../api/ws'
import { audioManager } from '../audio/audioManager'
import { handleSoundEvent, handleSoundMessage, resetGameSounds } from '../audio/useGameSounds'
import type {
  BidEntry,
  BidView,
  ChatMessage,
  ExposedView,
  GameFinished,
  LegalAction,
  MatchView,
  RevealCount,
  RoundResult,
  ScoreView,
  SeatView,
  Snapshot,
  TributeView,
  TrickView,
  TrumpDeclarationView,
  TrumpView,
  WildView
} from '../types'
import { cardInfo } from '../utils/cards'

/**
 * 牌桌状态（05 §4.5、04 §9）。
 *
 * 口径：
 *  - `state.snapshot` **整体覆盖**本地状态（04 §9.7），不与旧状态求并集；
 *  - `event.*` 只做「增量落到本地视图」，合法性/大小/得分一律不在这里算；
 *  - 断线重连只补状态，不补播历史动效（`silent=true` 走同一条增量通道）；
 *  - 服务端只在出牌收墩/结算/开局时推快照，`legal` 会随后续事件变旧，
 *    因此回合类事件后发一次 `state.resync`（不带 `last_seq`）拿最新快照，
 *    绝不在前端推断「哪些牌能出」。
 */

export interface Banner {
  id: number
  text: string
  kind: 'info' | 'action' | 'warn' | 'win'
}

const DEAL_STEP_MS = 45
const DEAL_MAX_MS = 900
const REFRESH_DEBOUNCE_MS = 120
const BANNER_MS = 2600

/** 动作类错误码：文案常驻在动作条上方（05 §4.5.3「原因提示常驻」） */
const ACTION_ERROR_CODES = new Set([
  'NO_SEAT',
  'NOT_YOUR_TURN',
  'BAD_ACTION',
  'PASS_NOT_ALLOWED',
  'NOT_IN_HAND',
  'WRONG_CARD_COUNT',
  'ILLEGAL_PLAY',
  'BAD_REVEAL',
  'REVEAL_CLOSED',
  'BAD_BURY',
  'BAD_TRUMP',
  'TRIBUTE_NOT_ACTIVE',
  'BAD_TRIBUTE',
  'NOT_STARTED',
  'NOT_SETTLED',
  'PLAYING',
  'NOT_HOST',
  'SEAT_INVALID',
  'SEAT_TAKEN',
  'SEAT_NOT_SELECTABLE',
  'ROOM_FULL',
  'NOT_ENOUGH',
  'NOT_READY',
  'ROOM_SPECTATE_FULL',
  'SPECTATE_TARGET_INVALID',
  'SPECTATE_TARGET_FULL',
  'SPECTATE_NOT_ALLOWED'
])

function emptySeat(seat: number): SeatView {
  return {
    seat,
    occupied: false,
    login_id: null,
    display_name: '',
    is_host: false,
    is_guest: false,
    team_no: null,
    ready: false,
    connected: false,
    hand_count: 0,
    reveal: { bright: 0, dim: 0 },
    bright_cards: [],
    round_score: 0,
    total_score: 0,
    spectator_count: 0
  }
}

function normalizeSeats(raw: unknown): SeatView[] {
  const list = Array.isArray(raw) ? raw : []
  return [0, 1, 2, 3].map((seat) => {
    const item = (list[seat] || {}) as Partial<SeatView>
    const reveal: Partial<RevealCount> = item.reveal || {}
    return {
      ...emptySeat(seat),
      ...item,
      seat,
      reveal: {
        bright: Number(reveal.bright || 0),
        dim: Number(reveal.dim || 0)
      },
      bright_cards: Array.isArray(item.bright_cards) ? [...item.bright_cards] : []
    }
  })
}

/** 摊牌区空壳：4 席、无牌（05 §4.5.5） */
function emptyExposed(): ExposedView {
  return {
    played_by_seat: [[], [], [], []],
    captured_by_seat: [[], [], [], []],
    played_counts: [0, 0, 0, 0],
    captured_counts: [0, 0, 0, 0],
    score_cards: []
  }
}

/** `trick` / `last_trick` 只增字段：missing 段降级为空，`passed` 恒为排序去重数组 */
function normalizeTrick(raw: unknown): TrickView | null {
  if (!raw || typeof raw !== 'object') return null
  const item = raw as Partial<TrickView>
  const plays = Array.isArray(item.plays)
    ? item.plays.map((play) => ({
        seat: Number(play.seat || 0),
        cards: Array.isArray(play.cards) ? play.cards.map((card) => String(card)) : []
      }))
    : []
  const passed = Array.isArray(item.passed)
    ? [...new Set(item.passed.map((seat) => Number(seat)).filter((seat) => Number.isFinite(seat)))]
        .sort((left, right) => left - right)
    : []
  return {
    ...item,
    trick_no: Number(item.trick_no || 0),
    lead_seat:
      item.lead_seat === undefined || item.lead_seat === null ? null : Number(item.lead_seat),
    plays,
    passed
  }
}

function normalizeBidEntry(raw: unknown): BidEntry | null {
  if (!raw || typeof raw !== 'object') return null
  const item = raw as Partial<BidEntry>
  const seat = Number(item.seat)
  if (!Number.isFinite(seat)) return null
  return {
    seat,
    action: String(item.action || ''),
    mode: String(item.mode || ''),
    cards: Array.isArray(item.cards) ? item.cards.map((card) => String(card)) : [],
    suit: item.suit === null || item.suit === undefined ? null : String(item.suit),
    count: Number(item.count || 0),
    no_trump: Boolean(item.no_trump),
    label: String(item.label || '')
  }
}

function seatList(raw: unknown, fallback: number[]): number[] {
  if (!Array.isArray(raw)) return [...fallback]
  const seats = raw
    .map((seat) => Number(seat))
    .filter((seat) => Number.isFinite(seat) && seat >= 0 && seat <= 3)
  return [...new Set(seats)].sort((left, right) => left - right)
}

/** `bid` 只增不删：老快照/非亮主阶段缺失即 null（04 §9.6） */
function normalizeBid(raw: unknown): BidView | null {
  if (!raw || typeof raw !== 'object') return null
  const data = raw as Partial<BidView>
  const seats = seatList(data.seats, [0, 1, 2, 3])
  const submitted = seatList(data.submitted, [])
  const pending = Array.isArray(data.pending)
    ? seatList(data.pending, seats.filter((seat) => !submitted.includes(seat)))
    : seats.filter((seat) => !submitted.includes(seat))
  const bids = Array.isArray(data.bids)
    ? data.bids.map(normalizeBidEntry).filter((item): item is BidEntry => Boolean(item))
    : []
  return {
    open: data.open !== false,
    seats,
    submitted,
    pending,
    bids,
    deadline:
      typeof data.deadline === 'number' && Number.isFinite(data.deadline) ? data.deadline : null
  }
}

/** `exposed` 只增不删：老快照没有该段时给空壳，四席长度恒为 4 */
function normalizeExposed(raw: unknown): ExposedView {
  const base = emptyExposed()
  if (!raw || typeof raw !== 'object') return base
  const data = raw as Partial<ExposedView>
  const seatList = (value: unknown): string[][] =>
    [0, 1, 2, 3].map((seat) => {
      const list = Array.isArray(value) ? value[seat] : null
      return Array.isArray(list) ? list.map((card) => String(card)) : []
    })
  const counts = (value: unknown, fallback: string[][]): number[] =>
    [0, 1, 2, 3].map((seat) => {
      const item = Array.isArray(value) ? Number(value[seat]) : NaN
      return Number.isFinite(item) ? item : fallback[seat].length
    })
  const played = seatList(data.played_by_seat)
  const captured = seatList(data.captured_by_seat)
  return {
    played_by_seat: played,
    captured_by_seat: captured,
    played_counts: counts(data.played_counts, played),
    captured_counts: counts(data.captured_counts, captured),
    score_cards: Array.isArray(data.score_cards)
      ? data.score_cards.map((item) => ({
          seat: Number(item.seat || 0),
          card: String(item.card || ''),
          kind: String(item.kind || ''),
          label: String(item.label || ''),
          points: Number(item.points || 0)
        }))
      : []
  }
}

/** 快照只增不删：缺字段必须能降级（04 §9.6） */
function normalizeSnapshot(raw: Record<string, unknown>): Snapshot {
  const data = raw as unknown as Snapshot
  const room = (data.room || {}) as Snapshot['room']
  return {
    ...data,
    room: {
      ...room,
      rule_brief: room.rule_brief || {},
      rule_name: room.rule_name || '',
      rule_family_name: room.rule_family_name || ''
    },
    viewer: data.viewer || { is_host: false, is_guest: false, member_role: '', can_end_game: false },
    seats: normalizeSeats(data.seats),
    exposed: normalizeExposed(data.exposed),
    trick: normalizeTrick(data.trick),
    last_trick: normalizeTrick(data.last_trick),
    bid: normalizeBid(data.bid),
    hand: Array.isArray(data.hand) ? [...data.hand] : [],
    legal: { actions: Array.isArray(data.legal?.actions) ? [...data.legal.actions] : [] },
    reveal: data.reveal || null,
    paused: data.paused || { paused: false, by_seat: null, note: null },
    result: data.result || null,
    spectate: data.spectate || null
  }
}

function sameCardSet(left: string[], right: string[]): boolean {
  if (left.length !== right.length) return false
  const a = [...left].sort()
  const b = [...right].sort()
  return a.every((value, index) => value === b[index])
}

export const useGameStore = defineStore('game', () => {
  const snapshot = ref<Snapshot | null>(null)
  const chat = ref<ChatMessage[]>([])
  const connected = ref(false)
  const connectionDetail = ref('')
  const roomCode = ref('')
  const banner = ref<Banner | null>(null)
  const finished = ref<GameFinished | null>(null)
  const roomClosed = ref(false)
  const roomGone = ref(false)
  const terminalError = ref('')
  /** 最近一次动作/连接错误（ActionBar 常驻原因位） */
  const actionError = ref('')
  const lastSeq = ref(0)
  const dealing = ref(false)
  const dealToken = ref(0)
  const firstLeadSeat = ref<number | null>(null)
  /** 本人暗亮的牌实例 ID（暗亮不下发牌面，只有自己知道亮过哪张） */
  const dimCards = ref<string[]>([])
  /** 上一墩（本地由 `event.trick_settled` 拼，重连后不补播） */
  const lastTrick = ref<TrickView | null>(null)
  /** 亮主竞拍窗口（服务端快照 `bid` + `event.bid_opened` / `event.bid_submitted`） */
  const bidLocalSubmitted = ref(false)
  /** 最终定主（`event.trump_declared` 只接收一次；新一局发牌时清空） */
  const trumpDeclaration = ref<TrumpDeclarationView | null>(null)
  /** 最近一墩：事件 `lastTrick` 优先，缺失时退回快照 `last_trick`（05 §4.5.5） */
  const recentTrick = computed<TrickView | null>(
    () => lastTrick.value || snapshot.value?.last_trick || null
  )
  /** 提前收桌（未打满） */
  const aborted = ref(false)

  const nowMs = ref(Date.now())

  let bannerSeq = 0
  let bannerTimer: number | undefined
  let dealTimer: number | undefined
  let refreshTimer: number | undefined
  let tickTimer: number | undefined
  let pendingDeal = false
  let pendingDim = ''
  let everOpened = false

  const selfSeat = computed(() => snapshot.value?.self_seat ?? null)
  const isSpectator = computed(() => selfSeat.value === null)
  const seats = computed<SeatView[]>(() => snapshot.value?.seats || normalizeSeats([]))
  /** 服务端按入座序号放行第 2/3 位；前端只再判断当前是否真有空座 */
  const canPickSeat = computed(
    () =>
      snapshot.value?.can_pick_seat === true &&
      snapshot.value?.status === 'waiting' &&
      seats.value.some((item) => !item.occupied)
  )
  const mySeat = computed<SeatView | null>(() =>
    selfSeat.value === null ? null : seats.value[selfSeat.value] || null
  )
  const spectate = computed(() => snapshot.value?.spectate ?? null)
  const spectateSeat = computed(() => spectate.value?.target_seat ?? null)
  /** 当前视角座位：在座本人 / 观战目标 / 无 */
  const lookSeat = computed(() => selfSeat.value ?? spectateSeat.value)
  const lookSeatView = computed<SeatView | null>(() =>
    lookSeat.value === null ? null : seats.value[lookSeat.value] || null
  )
  const hand = computed(() => snapshot.value?.hand || [])
  const phase = computed(() => snapshot.value?.phase || (snapshot.value?.status === 'waiting' ? 'waiting' : ''))
  const subPhase = computed(() => snapshot.value?.sub_phase || null)
  const turn = computed(() => snapshot.value?.turn ?? null)
  const status = computed(() => snapshot.value?.status || 'waiting')
  const legal = computed<LegalAction[]>(() => snapshot.value?.legal?.actions || [])
  const legalPlays = computed(() => legal.value.filter((item) => item.action === 'play'))
  /** 升级(双扣)：服务端给的「任选」出牌动作（open=true；带 count 时须恰好选 N 张） */
  const openPlay = computed<LegalAction | null>(
    () => legalPlays.value.find((item) => item.open === true) || null
  )
  const legalReveals = computed(() => legal.value.filter((item) => item.action === 'reveal'))
  /** 升级(双扣)：亮主 / 反主候选（服务端已按可亮性枚举） */
  const legalBids = computed(() =>
    legal.value.filter((item) => item.action === 'reveal_trump' || item.action === 'counter_trump')
  )
  /** 升级(双扣)：亮主窗口（只读服务端；非 BID 阶段/null 时为 null） */
  const bidView = computed<BidView | null>(() => snapshot.value?.bid || null)
  /** 已提交座位：服务端 `bid.submitted` + 本人已发出但还没等到广播的乐观态 */
  const bidSubmittedSeats = computed<number[]>(() => {
    const view = bidView.value
    if (!view) return []
    const set = new Set(view.submitted)
    if (bidLocalSubmitted.value && selfSeat.value !== null) set.add(selfSeat.value)
    return [...set].sort((left, right) => left - right)
  })
  const bidPendingSeats = computed<number[]>(() => {
    const view = bidView.value
    if (!view) return []
    const submitted = new Set(bidSubmittedSeats.value)
    const seats = view.seats.length ? view.seats : [0, 1, 2, 3]
    return seats.filter((seat) => !submitted.has(seat))
  })
  /** 本人是否已经提交亮主（含乐观态；提交后不可再改） */
  const myBidSubmitted = computed(
    () => selfSeat.value !== null && bidSubmittedSeats.value.includes(selfSeat.value)
  )
  /** 共享亮主 deadline 的剩余秒数（只读服务端 bid.deadline / snapshot.deadline） */
  const bidDeadlineSeconds = computed(() => {
    const value = bidView.value?.deadline ?? snapshot.value?.deadline
    if (typeof value !== 'number' || !Number.isFinite(value)) return null
    return Math.max(0, Math.ceil(value - nowMs.value / 1000))
  })
  /** 亮主可操作条件：BID 阶段不看 `turn`（`turn` 为 null），只看本人未提交且有服务端候选 */
  const canBid = computed(
    () =>
      phase.value === 'bid' &&
      selfSeat.value !== null &&
      !myBidSubmitted.value &&
      legalBids.value.length > 0
  )
  /** 升级(双扣)：扣底动作（只给庄家，`count` 是必须扣回的张数） */
  const legalBury = computed(() => legal.value.filter((item) => item.action === 'bury_bottom'))
  const trick = computed<TrickView | null>(() => snapshot.value?.trick || null)
  /** 掼蛋接风领出座位：只在新一墩尚未有人出牌时有效（`trick.relay_seat`） */
  const relaySeat = computed<number | null>(() => {
    const current = trick.value
    if (!current || (current.plays?.length || 0) > 0) return null
    const value = current.relay_seat
    return typeof value === 'number' ? value : null
  })
  /** 摊牌区数据：按席位已打出 / 已收 + 分牌归属（05 §4.5.5，服务端公开字段） */
  const exposed = computed<ExposedView>(() => snapshot.value?.exposed || emptyExposed())
  const reveal = computed(() => snapshot.value?.reveal || null)
  const result = computed<RoundResult | null>(() => snapshot.value?.result || null)
  const match = computed<MatchView | null>(() => snapshot.value?.game?.match || null)
  const room = computed(() => snapshot.value?.room || null)
  const deckCount = computed(() => Number(room.value?.rule_brief?.decks || 2))
  const turnTimeout = computed(() => room.value?.rule_brief?.turn_timeout || { enabled: false, seconds: 0 })
  const roundNo = computed(() => Number(snapshot.value?.round_no || match.value?.round_no || 0))
  /** 升级(双扣) 桌头口径（05 §4.5.2）：主牌、庄家、本局分、抠底位 */
  const isShuangkou = computed(() => room.value?.rule_family_code === 'shuangkou')
  const trump = computed<TrumpView | null>(() => snapshot.value?.trump || null)
  const scoreView = computed<ScoreView | null>(() => snapshot.value?.score || null)
  const levelNo = computed(() => Number(snapshot.value?.level_no ?? scoreView.value?.level_no ?? 0))
  const trumpSuit = computed(() => snapshot.value?.trump_suit ?? scoreView.value?.trump_suit ?? null)
  const dealerSeat = computed(() => {
    const value = scoreView.value?.dealer_seat ?? match.value?.dealer_seat
    return typeof value === 'number' ? value : null
  })
  const teams = computed(() => snapshot.value?.teams || match.value?.teams || [])
  const defenderPoints = computed(() => Number(scoreView.value?.defender_points || 0))
  const bottomInfo = computed(() => snapshot.value?.bottom || null)
  const squeeze = computed(() => scoreView.value?.squeeze || null)
  /** 掼蛋 桌头口径（05 §4.5.2）：级牌、逢人配、贡牌状态、上下游 */
  const isGuandan = computed(() => room.value?.rule_family_code === 'guandan')
  const wild = computed<WildView | null>(() => snapshot.value?.wild || null)
  const tribute = computed<TributeView | null>(() => snapshot.value?.tribute || null)
  const viewer = computed(
    () => snapshot.value?.viewer || { is_host: false, is_guest: false, member_role: '', can_end_game: false }
  )
  const isHost = computed(() => Boolean(viewer.value.is_host))
  const canEndGame = computed(() => Boolean(viewer.value.can_end_game))
  const isMyTurn = computed(
    () => selfSeat.value !== null && turn.value === selfSeat.value && phase.value !== 'settled'
  )
  const everyoneReady = computed(
    () => seats.value.length === 4 && seats.value.every((seat) => seat.login_id && seat.ready)
  )
  const seatedCount = computed(() => seats.value.filter((seat) => seat.login_id).length)
  const brightCards = computed(() => lookSeatView.value?.bright_cards || [])
  /** 服务端 `legal` 里出现过的牌（只做集合比对，不推断合法性） */
  const playableCards = computed(() => {
    // 带 count 的 open（升级双扣完全缺门「任选 N 张」）：任意 N 张都可提交 → 整手可点。
    // 不带 count 的 open（升级甩牌 / 掼蛋任选提交）只放开提交，亮暗提示仍取具体候选：
    // 掼蛋跟牌时不能把整手牌点亮，否则「哪些牌参与合法组合」的提示会失效。
    if (openPlay.value && Number(openPlay.value.count || 0) > 0) return new Set(hand.value)
    const set = new Set<string>()
    for (const item of legalPlays.value) {
      for (const card of item.cards || []) set.add(card)
    }
    return set
  })
  const deadlineSeconds = computed(() => {
    const value = snapshot.value?.deadline
    if (typeof value !== 'number' || !Number.isFinite(value)) return null
    return Math.max(0, Math.ceil(value - nowMs.value / 1000))
  })
  /** 整场结束的最终名次：重连后没有 `event.game_finished` 时用快照的 match 兜底 */
  const gameOverScores = computed(() => {
    if (finished.value) return finished.value.scores
    if (status.value !== 'finished' || !match.value) return []
    return match.value.ranking.map((item) => ({
      seat: item.seat,
      name: seats.value[item.seat]?.display_name || `座位${item.seat + 1}`,
      team_no: 0,
      total: item.total,
      rank: item.rank
    }))
  })
  const gameOverVisible = computed(() => {
    if (finished.value || status.value === 'finished') return true
    // 等待阶段关房不算「整场结束」；只有打过局（有局数/累计）才出 GAME OVER
    return roomClosed.value && (roundNo.value > 0 || Number(match.value?.round_no || 0) > 0)
  })

  function seatName(seat: number | null | undefined): string {
    if (seat === null || seat === undefined) return '牌桌'
    return seats.value[seat]?.display_name || `座位${seat + 1}`
  }
  /** 当前轮到出牌的座位昵称（turn 为 null / 未开局时为空串），用于动作条点名等待谁 */
  const turnName = computed(() => (turn.value === null ? '' : seatName(turn.value)))

  function flash(text: string, kind: Banner['kind'] = 'info'): void {
    if (!text) return
    banner.value = { id: ++bannerSeq, text, kind }
    if (bannerTimer !== undefined) window.clearTimeout(bannerTimer)
    bannerTimer = window.setTimeout(() => {
      banner.value = null
    }, BANNER_MS)
  }

  function startDeal(handCount: number): void {
    dealToken.value += 1
    dealing.value = true
    if (dealTimer !== undefined) window.clearTimeout(dealTimer)
    dealTimer = window.setTimeout(() => {
      dealing.value = false
    }, Math.min(handCount * DEAL_STEP_MS + 220, DEAL_MAX_MS))
  }

  function startTicker(): void {
    if (tickTimer !== undefined) return
    tickTimer = window.setInterval(() => {
      nowMs.value = Date.now()
    }, 500)
  }

  function stopTicker(): void {
    if (tickTimer !== undefined) {
      window.clearInterval(tickTimer)
      tickTimer = undefined
    }
  }

  /** 回合类事件后取最新快照：`state.resync` 不带 `last_seq` → 服务端回整包（04 §9.7） */
  function requestRefresh(): void {
    if (!connected.value) return
    if (refreshTimer !== undefined) window.clearTimeout(refreshTimer)
    refreshTimer = window.setTimeout(() => {
      refreshTimer = undefined
      sendMessage('state.resync', {})
    }, REFRESH_DEBOUNCE_MS)
  }

  /** 摊牌区「已打出」增量：事件到达即补，快照随后覆盖为服务端权威值（05 §4.5.5） */
  function accumulatePlayed(seat: number, cards: string[]): void {
    const view = snapshot.value
    if (!view || !cards.length) return
    if (seat < 0 || seat > 3) return
    const exposedView = view.exposed || emptyExposed()
    const target = exposedView.played_by_seat[seat]
    for (const card of cards) {
      if (card && !target.includes(card)) target.push(card)
    }
    exposedView.played_counts[seat] = target.length
    view.exposed = exposedView
  }

  function applySnapshot(raw: Record<string, unknown>): void {
    const previousRound = snapshot.value?.round_no
    const next = normalizeSnapshot(raw)
    snapshot.value = next
    // 快照是服务端权威状态：亮主窗口/已提交以快照覆盖本地（含乐观提交态）
    bidLocalSubmitted.value = false
    // 新一局或新的亮主窗口开启：丢弃上一局最终定主条；同一局扣底阶段重连可保留已收到的定主
    if (next.bid || (typeof previousRound === 'number' && next.round_no !== previousRound)) {
      trumpDeclaration.value = null
    }
    // 快照整包覆盖（04 §9.7）：服务端给出 `last_trick`（含 null）时同步最近一墩，
    // 老快照没有该字段则保留事件拼出的 `lastTrick` 降级使用
    if (Object.prototype.hasOwnProperty.call(raw, 'last_trick')) {
      lastTrick.value = next.last_trick ? normalizeTrick(next.last_trick) : null
    }
    const seq = Number(next.last_seq ?? next.lastSeq ?? 0)
    if (seq > lastSeq.value) lastSeq.value = seq
    // 新快照代表服务端已经收口了上一条错误，常驻原因位随之清空
    actionError.value = ''
    if (pendingDeal) {
      pendingDeal = false
      startDeal(next.hand.length)
    }
  }

  function applyEvent(type: string, data: Record<string, unknown>, silent: boolean): void {
    const view = snapshot.value
    if (!view) return
    // 08 §5：唯一音效接线点；snapshot/delta/silent=true 一律不走到这里
    if (!silent) handleSoundEvent(type, data, selfSeat.value)
    const seatNo = data.seat === null || data.seat === undefined ? null : Number(data.seat)

    switch (type) {
      case 'event.seat_changed': {
        if (seatNo === null) {
          const index = view.seats.findIndex((item) => item.login_id === data.login_id)
          if (index >= 0) view.seats[index] = emptySeat(index)
        } else {
          const current = view.seats[seatNo] || emptySeat(seatNo)
          view.seats[seatNo] = {
            ...current,
            occupied: true,
            login_id: String(data.login_id || ''),
            display_name: String(data.display_name || current.display_name || ''),
            is_guest: Boolean(data.is_guest),
            connected: Boolean(data.connected),
            is_host: String(data.login_id || '') === view.room.host_login_id,
            ready: current.login_id === data.login_id ? current.ready : false
          }
        }
        requestRefresh()
        break
      }
      case 'event.ready_changed': {
        if (seatNo !== null && view.seats[seatNo]) view.seats[seatNo].ready = Boolean(data.ready)
        break
      }
      case 'event.game_started': {
        view.status = 'playing'
        view.round_no = Number(data.round_no || 1)
        finished.value = null
        roomClosed.value = false
        aborted.value = false
        view.result = null
        lastTrick.value = null
        view.last_trick = null
        view.bid = null
        bidLocalSubmitted.value = false
        trumpDeclaration.value = null
        dimCards.value = []
        actionError.value = ''
        if (!silent) flash('开局，发牌中', 'info')
        requestRefresh()
        break
      }
      case 'event.dealt': {
        view.trick = null
        view.last_trick = null
        view.bid = null
        bidLocalSubmitted.value = false
        trumpDeclaration.value = null
        view.result = null
        view.exposed = emptyExposed()
        lastTrick.value = null
        dimCards.value = []
        firstLeadSeat.value = data.first_lead_seat === undefined ? null : Number(data.first_lead_seat)
        pendingDeal = true
        requestRefresh()
        break
      }
      case 'event.phase_changed': {
        view.phase = String(data.phase || view.phase || '')
        if (data.turn_seat !== undefined) {
          // BID 阶段服务端显式下发 turn_seat=null（无单一行动座位）；不能用 Number(null)=0
          view.turn = data.turn_seat === null ? null : Number(data.turn_seat)
        }
        view.deadline = typeof data.deadline === 'number' ? data.deadline : null
        if (view.phase !== 'bid') view.bid = null
        requestRefresh()
        break
      }
      case 'event.turn_changed': {
        view.turn = data.seat === undefined || data.seat === null ? null : Number(data.seat)
        view.phase = String(data.phase || view.phase || '')
        view.sub_phase = data.sub_phase === undefined ? view.sub_phase : (data.sub_phase as string | null)
        view.deadline = typeof data.deadline === 'number' ? data.deadline : null
        if (!silent && view.turn === selfSeat.value && view.turn !== null) {
          const relay = view.phase === 'play' && view.trick?.relay_seat === selfSeat.value
          const hint =
            view.phase === 'reveal'
              ? '轮到你亮牌'
              : relay
                ? '轮到你接风领出'
                : view.sub_phase === 'lead'
                  ? '轮到你领出 · 本轮先出'
                  : '轮到你出牌'
          flash(hint, 'action')
        }
        requestRefresh()
        break
      }
      case 'event.revealed': {
        if (seatNo !== null && view.seats[seatNo]) {
          const target = view.seats[seatNo]
          const count = Number(data.count || 0)
          const mode = String(data.mode || '')
          if (mode === 'bright') {
            target.reveal.bright += count
            const cards = Array.isArray(data.cards) ? (data.cards as string[]) : []
            target.bright_cards = [...(target.bright_cards || []), ...cards]
          } else {
            target.reveal.dim += count
            if (seatNo === selfSeat.value && pendingDim) {
              dimCards.value = [...dimCards.value, pendingDim]
            }
          }
          if (!silent) {
            flash(`${seatName(seatNo)} ${mode === 'bright' ? '明亮' : '暗亮'} ${count} 张`, 'action')
          }
        }
        pendingDim = ''
        requestRefresh()
        break
      }
      case 'event.reveal_skipped': {
        // 07 §2.5（I2）：显式「不亮牌」按座位整局生效，只播报座位、不带牌面
        const skipped = Array.isArray(data.skipped_seats)
          ? (data.skipped_seats as unknown[]).map((item) => Number(item))
          : []
        if (view.reveal) {
          view.reveal.skipped_seats = skipped
          view.reveal.pending_seats = (view.reveal.pending_seats || []).filter(
            (item) => !skipped.includes(item)
          )
        }
        if (!silent) flash(`${seatName(seatNo)} 不亮牌`, 'action')
        requestRefresh()
        break
      }
      case 'event.reveal_forced': {
        if (seatNo !== null && view.seats[seatNo]) {
          view.seats[seatNo].reveal.bright += 1
          if (typeof data.card === 'string') {
            view.seats[seatNo].bright_cards = [...(view.seats[seatNo].bright_cards || []), data.card]
          }
        }
        if (!silent) flash('第 4 张可亮牌强制明亮', 'action')
        requestRefresh()
        break
      }
      case 'event.reveal_closed': {
        if (view.reveal) view.reveal.open = false
        requestRefresh()
        break
      }
      case 'event.played': {
        if (seatNo !== null) {
          const cards = Array.isArray(data.cards) ? (data.cards as string[]) : []
          const current: TrickView = view.trick || {
            trick_no: Number(data.trick_no || 1),
            lead_seat: seatNo,
            plays: [],
            passed: []
          }
          current.plays = [...current.plays.filter((item) => item.seat !== seatNo), { seat: seatNo, cards }]
          // 掼蛋：任一出牌都会开启新一轮跟牌，之前本轮已过标记清零（07 §3.2/§3.10）
          current.passed = []
          // 接风领出已经落牌，提示随之结束
          current.relay_seat = null
          if (current.lead_seat === null || current.lead_seat === undefined) current.lead_seat = seatNo
          view.trick = current
          accumulatePlayed(seatNo, cards)
          if (seatNo === lookSeat.value) {
            const removed = new Set(cards)
            view.hand = view.hand.filter((card) => !removed.has(card))
          }
          const target = view.seats[seatNo]
          if (target && data.hand_count !== undefined) target.hand_count = Number(data.hand_count || 0)
          // 甩牌被管住：服务端已改出最小合法组合，前端只播报原因（05 §4.5.2）
          if (data.corrected && !silent) {
            flash(String(data.note || '甩牌被管住，已按规则改出最小组合'), 'warn')
          }
          // 掼蛋：逢人配所代牌由服务端解析，前端只播报（05 §4.5.2）
          if (data.declared_text && !silent) {
            flash(`${seatName(seatNo)} 逢人配：${String(data.declared_text)}`, 'action')
          }
          if (data.report_count && !silent) {
            flash(`${seatName(seatNo)} 报牌，剩 ${Number(data.report_count)} 张`, 'action')
          }
        }
        requestRefresh()
        break
      }
      case 'event.passed': {
        if (seatNo !== null) {
          const current: TrickView = view.trick || {
            trick_no: 1,
            lead_seat: null,
            plays: [],
            passed: []
          }
          current.passed = [
            ...new Set([...(current.passed || []), seatNo])
          ].sort((left, right) => left - right)
          view.trick = current
          if (!silent) flash(`${seatName(seatNo)} 过`, 'info')
        }
        break
      }
      case 'event.trick_settled': {
        const plays = Array.isArray(data.cards) ? (data.cards as TrickView['plays']) : []
        // 掼蛋：过牌座位属于结算的这一墩，随 `lastTrick` 保留（新一墩由 event.played 清除）
        const passed = [...(view.trick?.passed || [])]
        // 上一墩的赢家由服务端判定（`winner_seat`），不再拿首引者兜底（改正 #1）
        lastTrick.value = {
          trick_no: Number(data.trick_no || 0),
          lead_seat: data.lead_seat === undefined ? null : Number(data.lead_seat),
          winner_seat:
            data.winner_seat === undefined || data.winner_seat === null
              ? null
              : Number(data.winner_seat),
          winner_team_no:
            data.winner_team_no === undefined || data.winner_team_no === null
              ? null
              : Number(data.winner_team_no),
          points: Number(data.points || 0),
          plays: plays.map((item) => ({ seat: Number(item.seat), cards: [...(item.cards || [])] })),
          passed
        }
        for (const item of lastTrick.value.plays) accumulatePlayed(item.seat, item.cards)
        const nextLead =
          data.next_lead_seat === undefined || data.next_lead_seat === null
            ? data.winner_seat === undefined || data.winner_seat === null
              ? null
              : Number(data.winner_seat)
            : Number(data.next_lead_seat)
        view.trick = {
          trick_no: Number(data.trick_no || 0) + 1,
          lead_seat: nextLead,
          relay_seat: data.relay ? nextLead : null,
          plays: [],
          passed: []
        }
        // 掼蛋接风：服务端已定下一手领出人，这里只播报（07 §3.8）
        if (data.relay && !silent) {
          const nextLead = data.next_lead_seat === undefined ? null : Number(data.next_lead_seat)
          flash(`${seatName(nextLead)} 接风`, 'win')
        }
        requestRefresh()
        break
      }
      case 'event.round_settled': {
        view.status = 'settled'
        view.result = data as unknown as RoundResult
        const deltas = Array.isArray(data.score_delta) ? (data.score_delta as number[]) : []
        const detail = (data.detail || {}) as Record<string, unknown>
        const totals = Array.isArray(detail.totals) ? (detail.totals as number[]) : null
        view.seats.forEach((item, index) => {
          if (deltas[index] !== undefined) item.round_score = Number(deltas[index])
          if (totals && totals[index] !== undefined) item.total_score = Number(totals[index])
        })
        if (!silent) flash(`第 ${Number(data.round_no || 0)} 局结算`, 'win')
        requestRefresh()
        break
      }
      case 'event.game_finished': {
        finished.value = data as unknown as GameFinished
        view.status = 'finished'
        aborted.value = Boolean((data as { aborted?: boolean }).aborted)
        if (!silent) flash('本场结束', 'win')
        break
      }
      case 'event.room_closed': {
        roomClosed.value = true
        // 局中/结算后被收桌才算「本场提前结束」；等待阶段关房只是关房
        if (!finished.value) aborted.value = view.status === 'playing' || view.status === 'settled'
        view.status = 'closed'
        closeSocket()
        connected.value = false
        break
      }
      case 'event.spectate_changed': {
        const counts = Array.isArray(data.seat_viewer_counts) ? (data.seat_viewer_counts as number[]) : null
        if (counts) {
          view.seats.forEach((item, index) => {
            item.spectator_count = Number(counts[index] || 0)
          })
        }
        const mine = view.spectate
        if (mine && data.target_login_id && mine.target_login_id === data.target_login_id) {
          mine.viewer_count = Number(data.viewer_count || 0)
        }
        if (data.target_seat === null && data.target_login_id) {
          if (mine && mine.target_login_id === data.target_login_id) {
            view.spectate = null
            if (!silent) flash('观战目标已离座，请重新选择', 'warn')
          }
        }
        break
      }
      case 'event.auto_action': {
        if (!silent) {
          if (view.phase === 'bid' || view.bid) {
            // 亮主窗口到点：未提交座位由服务端按「不亮主」自动提交（07 §0.5/§1.3）
            flash(`${seatName(seatNo)} 亮主超时，按不亮主`, 'warn')
          } else {
            flash('超时，已按规则自动出牌', 'warn')
          }
        }
        requestRefresh()
        break
      }
      /* ---- 升级(双扣)：亮主 / 扣底 / 抠底播报（只读服务端字段，不推断规则） ---- */
      case 'event.bid_opened': {
        // 四家同时开放竞拍：初始化亮主窗口（无单一行动座位，turn 显式清空）
        const seats = seatList(data.seats, [0, 1, 2, 3])
        const deadline =
          typeof data.deadline === 'number' && Number.isFinite(data.deadline)
            ? data.deadline
            : null
        view.bid = {
          open: true,
          seats,
          submitted: [],
          pending: [...seats],
          bids: [],
          deadline
        }
        view.turn = null
        view.deadline = deadline
        bidLocalSubmitted.value = false
        trumpDeclaration.value = null
        if (!silent) flash(`亮主开始 · 打 ${Number(data.level_no || 0)}`, 'action')
        requestRefresh()
        break
      }
      case 'event.bid_submitted': {
        // 每次提交（含不亮主/超时代提交）实时公开；只落服务端字段，不比较权重/时间
        const current: BidView = view.bid || {
          open: true,
          seats: [0, 1, 2, 3],
          submitted: [],
          pending: [0, 1, 2, 3],
          bids: [],
          deadline: typeof view.deadline === 'number' ? view.deadline : null
        }
        const entry = normalizeBidEntry(data)
        if (seatNo !== null && entry) {
          const submitted = Array.isArray(data.submitted_seats)
            ? seatList(data.submitted_seats, current.submitted)
            : seatList([...current.submitted, seatNo], current.submitted)
          const pending = Array.isArray(data.pending_seats)
            ? seatList(data.pending_seats, current.pending)
            : current.seats.filter((seat) => !submitted.includes(seat))
          current.submitted = submitted
          current.pending = pending
          // 同一座位只保留一条公开提交（事件重发/增量重放不重复展示）
          const index = current.bids.findIndex((item) => item.seat === entry.seat)
          if (index >= 0) current.bids.splice(index, 1, entry)
          else current.bids.push(entry)
          current.open = true
          view.bid = current
          if (seatNo === selfSeat.value) bidLocalSubmitted.value = false
          if (!silent) {
            const label = entry.label || (entry.mode === 'skip' ? '不亮主' : '已提交')
            flash(`${seatName(seatNo)} ${label}`, 'action')
          }
        }
        requestRefresh()
        break
      }
      case 'event.trump_declared': {
        // 亮主窗口关闭后服务端只发一次最终定主；重复事件不再接收/不重复播报
        if (trumpDeclaration.value) break
        trumpDeclaration.value = {
          seat: seatNo,
          mode: String(data.mode || ''),
          suit: data.suit === null || data.suit === undefined ? null : String(data.suit),
          no_trump: Boolean(data.no_trump),
          cards: Array.isArray(data.cards) ? (data.cards as string[]).map((card) => String(card)) : [],
          level_no: Number(data.level_no || 0),
          label: String(data.label || '已定主')
        }
        view.bid = null
        view.deadline = null
        bidLocalSubmitted.value = false
        if (!silent) {
          const label = String(data.label || '已定主')
          flash(seatNo === null ? label : `${seatName(seatNo)} ${label}`, 'action')
        }
        requestRefresh()
        break
      }
      case 'event.bottom_buried': {
        if (!silent) flash(`${seatName(seatNo)} 已扣底`, 'info')
        requestRefresh()
        break
      }
      case 'event.bottom_revealed': {
        if (!silent) {
          const triggered = Boolean(data.squeeze_triggered)
          const score = Number(data.squeeze_score || 0)
          const bottom = Number(data.bottom_score || 0)
          const multiplier = Number(data.multiplier || 0)
          flash(
            triggered
              ? `闲家抠底 ${score} 分（底分 ${bottom} × ${multiplier} 倍）`
              : '庄家保底，抠底 0',
            triggered ? 'win' : 'info'
          )
        }
        requestRefresh()
        break
      }
      case 'event.dealer_changed': {
        if (!silent && seatNo !== null && view.status === 'playing') {
          flash(`庄家：${seatName(seatNo)}`, 'info')
        }
        requestRefresh()
        break
      }
      /* ---- 掼蛋：贡牌 / 还贡 / 抗贡 / 过 A（只播报服务端字段，不推断规则） ---- */
      case 'event.tribute_opened': {
        if (!silent) {
          const mode = String(data.mode || '')
          flash(mode === 'double' ? '双下进贡开始' : '单下进贡开始', 'action')
        }
        requestRefresh()
        break
      }
      case 'event.tributed': {
        if (!silent) {
          const from = data.from_seat === undefined ? null : Number(data.from_seat)
          const to = data.to_seat === undefined ? null : Number(data.to_seat)
          const card = cardInfo(String(data.card || '')).alt
          flash(`${seatName(from)} 向 ${seatName(to)} 进贡 ${card}`, 'info')
        }
        requestRefresh()
        break
      }
      case 'event.returned': {
        if (!silent) {
          const from = data.from_seat === undefined ? null : Number(data.from_seat)
          const to = data.to_seat === undefined ? null : Number(data.to_seat)
          if (data.skipped || !data.card) {
            flash(`${seatName(from)} 无合适牌，跳过还贡`, 'info')
          } else {
            const card = cardInfo(String(data.card)).alt
            flash(`${seatName(from)} 还贡 ${card} 给 ${seatName(to)}`, 'info')
          }
        }
        requestRefresh()
        break
      }
      case 'event.tribute_resisted': {
        if (!silent) {
          const seats = Array.isArray(data.seats) ? (data.seats as number[]) : []
          const names = seats.map((seat) => seatName(seat)).join('、')
          flash(`抗贡：${names || '进贡方'} 手握双大王，头游先出`, 'win')
        }
        requestRefresh()
        break
      }
      case 'event.ace_result': {
        if (!silent) {
          const passed = Boolean(data.passed)
          const fails = Number(data.ace_fail_count || 0)
          flash(passed ? '打 A 通过，本场结束' : `打 A 未过（第 ${fails} 次）`, passed ? 'win' : 'warn')
        }
        requestRefresh()
        break
      }
      default: {
        if (type.startsWith('event.')) requestRefresh()
        break
      }
    }
  }

  function applyDelta(raw: Record<string, unknown>, silent: boolean): void {
    const events = Array.isArray(raw.events) ? (raw.events as Array<Record<string, unknown>>) : []
    for (const item of events) {
      const seq = Number(item.seq || 0)
      if (seq && seq <= lastSeq.value) continue
      const eventType = String(item.type || '')
      const eventData = (item.data || {}) as Record<string, unknown>
      if (eventType) applyEvent(eventType, eventData, true)
      if (seq > lastSeq.value) lastSeq.value = seq
    }
    const toSeq = Number(raw.to_seq || 0)
    if (toSeq > lastSeq.value) lastSeq.value = toSeq
    // 增量只补状态；`legal` 仍以随后整包快照为准
    requestRefresh()
  }

  function handleMessage(type: string, data: Record<string, unknown>, seq: number | null): void {
    if (seq !== null && seq > lastSeq.value) lastSeq.value = seq
    if (type === 'room.welcome') {
      const room = (data.room || {}) as Record<string, unknown>
      roomCode.value = String(room.room_code || roomCode.value)
      const history = Array.isArray(data.chat) ? (data.chat as ChatMessage[]) : []
      chat.value = history.slice(-300)
      return
    }
    if (type === 'state.snapshot') {
      applySnapshot(data)
      return
    }
    if (type === 'state.delta') {
      applyDelta(data, true)
      return
    }
    if (type === 'chat.message') {
      // 08 §3.1：系统播报不发声；历史消息走 room.welcome，不会到这里
      handleSoundMessage(type, data)
      const message = data as unknown as ChatMessage
      if (message && !chat.value.some((item) => item.id === message.id)) {
        chat.value.push(message)
        if (chat.value.length > 300) chat.value.splice(0, chat.value.length - 300)
      }
      return
    }
    if (type === 'pong') return
    if (type === 'error') {
      const code = String(data.code || '')
      const message = String(data.message || '操作失败')
      pendingDim = ''
      // 提交被服务端拒绝时撤销本地的「已提交」乐观态，允许按最新 legal 重试
      bidLocalSubmitted.value = false
      if (code === 'ROOM_CLOSED' || code === 'ROOM_NOT_FOUND') {
        roomGone.value = true
        closeSocket()
        connected.value = false
        return
      }
      // 动作类错误常驻在 ActionBar 原因位；其余（聊天频控等）只做一次性提示
      if (ACTION_ERROR_CODES.has(code)) actionError.value = message
      flash(message, 'warn')
      return
    }
    if (type.startsWith('event.')) applyEvent(type, data, false)
  }

  function enterRoom(code: string): void {
    roomCode.value = code
    resetGameSounds()
    snapshot.value = null
    chat.value = []
    finished.value = null
    roomClosed.value = false
    roomGone.value = false
    terminalError.value = ''
    actionError.value = ''
    connected.value = false
    connectionDetail.value = ''
    lastSeq.value = 0
    dealing.value = false
    dimCards.value = []
    lastTrick.value = null
    bidLocalSubmitted.value = false
    trumpDeclaration.value = null
    firstLeadSeat.value = null
    aborted.value = false
    everOpened = false
    pendingDeal = false
    pendingDim = ''
    nowMs.value = Date.now()
    startTicker()

    setMessageHandler(handleMessage)
    setStatusHandler((isUp, detail) => {
      connected.value = isUp
      if (isUp) {
        connectionDetail.value = ''
        if (everOpened) {
          flash('已重新连接', 'info')
          actionError.value = ''
        }
      } else {
        connectionDetail.value = detail || '连接已断开'
      }
    })
    setOpenHandler((reconnected) => {
      if (reconnected) {
        // 08 §4：回前台/重连后 800ms 静音期，不补播历史音效
        audioManager.notifyConnectionRestored()
        if (lastSeq.value > 0) {
          // 重连：带 last_seq 请服务端补增量；服务端同时会推整包快照，最终以快照为准
          sendMessage('state.resync', { last_seq: lastSeq.value })
        }
      }
      everOpened = true
    })
    setTerminalHandler((code, message) => {
      terminalError.value = message
      if (code === 'ROOM_NOT_FOUND' || code === 'ROOM_CLOSED') roomGone.value = true
      connected.value = false
      closeSocket()
    })

    openSocket(code)
  }

  function leaveRoom(): void {
    closeSocket()
    resetGameSounds()
    setMessageHandler(null)
    setStatusHandler(null)
    setOpenHandler(null)
    setTerminalHandler(null)
    if (bannerTimer !== undefined) window.clearTimeout(bannerTimer)
    if (dealTimer !== undefined) window.clearTimeout(dealTimer)
    if (refreshTimer !== undefined) window.clearTimeout(refreshTimer)
    stopTicker()
    snapshot.value = null
    chat.value = []
    roomCode.value = ''
    connected.value = false
    connectionDetail.value = ''
    banner.value = null
    finished.value = null
    roomClosed.value = false
    roomGone.value = false
    terminalError.value = ''
    actionError.value = ''
    lastSeq.value = 0
    dealing.value = false
    dimCards.value = []
    lastTrick.value = null
    bidLocalSubmitted.value = false
    trumpDeclaration.value = null
    firstLeadSeat.value = null
    aborted.value = false
    everOpened = false
    pendingDeal = false
    pendingDim = ''
  }

  /** 发 WS 消息；断线时把原因写进 ActionBar 常驻位（05 §4.5.3） */
  function send(type: string, data: Record<string, unknown> = {}): boolean {
    const ok = sendMessage(type, data)
    if (!ok) {
      actionError.value = '连接已断开，正在重连…'
      flash('连接已断开，正在重连…', 'warn')
    }
    return ok
  }

  function toggleReady(): void {
    send('seat.ready', {})
  }

  function startGame(turnTimeoutValue?: { enabled: boolean; seconds: number } | null): void {
    send('game.start', turnTimeoutValue ? { turn_timeout: turnTimeoutValue } : {})
  }

  function nextRound(): void {
    finished.value = null
    send('game.next', {})
  }

  function findPlayAction(cards: string[]): LegalAction | null {
    return (
      legalPlays.value.find((item) => sameCardSet(item.cards || [], cards)) ||
      null
    )
  }

  /** 提交出牌：只提交服务端 `legal` 中存在的组合（不做本地合法性推断） */
  function play(cards: string[]): boolean {
    if (!cards.length) return false
    const open = openPlay.value
    if (open) {
      const need = Number(open.count || 0)
      if (need > 0 && cards.length !== need) {
        actionError.value = `需要选择 ${need} 张牌（已选 ${cards.length} 张）`
        return false
      }
      actionError.value = ''
      return send('game.action', { action: 'play', cards: [...cards] })
    }
    const action = findPlayAction(cards)
    if (!action) {
      actionError.value = '这组牌不在服务端给出的可出范围，换一张试试'
      return false
    }
    actionError.value = ''
    return send('game.action', { action: 'play', cards: [...cards] })
  }

  function revealCard(cardID: string, mode: 'bright' | 'dim'): boolean {
    const action = legalReveals.value.find(
      (item) => item.mode === mode && (item.cards || []).length === 1 && item.cards?.[0] === cardID
    )
    if (!action) return false
    if (mode === 'dim') pendingDim = cardID
    actionError.value = ''
    return send('game.action', { action: 'reveal', mode, cards: [cardID] })
  }

  function pass(): boolean {
    return send('game.action', { action: 'pass' })
  }

  /** 升级(双扣)：亮主 / 反主（牌与动作一律取服务端 `legal`） */
  function bid(action: LegalAction): boolean {
    if (action.action !== 'reveal_trump' && action.action !== 'counter_trump') return false
    if (myBidSubmitted.value) return false
    actionError.value = ''
    const ok = send('game.action', { action: action.action, cards: action.cards || [] })
    if (ok) {
      // 提交后立即禁用/置「已提交」，不等下一次快照；最终仍以服务端广播/快照为准
      bidLocalSubmitted.value = true
    }
    return ok
  }

  /** 升级(双扣)：扣底——必须先选中服务端要求的张数 */
  function bury(cards: string[]): boolean {
    const need = Number(legalBury.value[0]?.count || 0)
    if (!need) return false
    if (cards.length !== need) {
      actionError.value = `必须扣回 ${need} 张底牌（已选 ${cards.length} 张）`
      return false
    }
    actionError.value = ''
    return send('game.action', { action: 'bury_bottom', cards: [...cards] })
  }

  function sendChat(content: string): boolean {
    const text = content.trim()
    if (!text) return false
    return send('chat.send', { content: text })
  }

  function followSeat(seat: number | null): void {
    send('spectate.target', { seat })
  }

  /** 等待阶段换座：服务端按空座与占用状态二次校验 */
  function takeSeat(seat: number): void {
    if (!canPickSeat.value) return
    actionError.value = ''
    send('seat.take', { seat })
  }

  function endGame(): void {
    send('game.finish', {})
  }

  function leaveSeat(): void {
    send('seat.leave', {})
  }

  return {
    snapshot,
    chat,
    connected,
    connectionDetail,
    roomCode,
    banner,
    finished,
    roomClosed,
    roomGone,
    terminalError,
    actionError,
    lastSeq,
    dealing,
    dealToken,
    firstLeadSeat,
    dimCards,
    lastTrick,
    aborted,
    selfSeat,
    isSpectator,
    canPickSeat,
    seats,
    mySeat,
    spectate,
    spectateSeat,
    lookSeat,
    lookSeatView,
    hand,
    phase,
    subPhase,
    turn,
    turnName,
    status,
    legal,
    legalPlays,
    openPlay,
    legalReveals,
    legalBids,
    legalBury,
    bidView,
    bidSubmittedSeats,
    bidPendingSeats,
    myBidSubmitted,
    bidDeadlineSeconds,
    canBid,
    trumpDeclaration,
    trick,
    relaySeat,
    recentTrick,
    exposed,
    reveal,
    result,
    match,
    room,
    deckCount,
    turnTimeout,
    roundNo,
    isShuangkou,
    trump,
    scoreView,
    levelNo,
    trumpSuit,
    dealerSeat,
    teams,
    defenderPoints,
    bottomInfo,
    squeeze,
    isGuandan,
    wild,
    tribute,
    viewer,
    isHost,
    canEndGame,
    isMyTurn,
    everyoneReady,
    seatedCount,
    brightCards,
    playableCards,
    deadlineSeconds,
    gameOverScores,
    gameOverVisible,
    seatName,
    flash,
    enterRoom,
    leaveRoom,
    send,
    toggleReady,
    startGame,
    nextRound,
    play,
    revealCard,
    bid,
    bury,
    pass,
    sendChat,
    followSeat,
    takeSeat,
    endGame,
    leaveSeat
  }
})
