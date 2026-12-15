// @vitest-environment jsdom
/**
 * U8：升级(双扣)亮主四家同时竞拍的 store 口径（04 §9.5/§9.6、05 §4.5.2/§4.5.3）。
 *
 * 覆盖：`bid_opened` 初始化窗口、`bid_submitted` 实时公开（含 skip）、
 * `turn=null` 时 `canBid` 不依赖 `turn`、本人提交后不可再改、
 * 快照 `bid` 覆盖本地、重连恢复、`trump_declared` 只接收一次并清空 `bid`。
 */
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useGameStore } from '../game'

const ws = vi.hoisted(() => ({
  sendMessage: vi.fn(() => true),
  openSocket: vi.fn(),
  closeSocket: vi.fn(),
  setMessageHandler: vi.fn(),
  setStatusHandler: vi.fn(),
  setOpenHandler: vi.fn(),
  setTerminalHandler: vi.fn()
}))

vi.mock('../../api/ws', () => ws)

type Handler = (type: string, data: Record<string, unknown>, seq: number | null) => void

function setup(): { game: ReturnType<typeof useGameStore>; send: Handler } {
  const pinia = createPinia()
  setActivePinia(pinia)
  const game = useGameStore()
  ws.setMessageHandler.mockClear()
  game.enterRoom('123456')
  const handler = ws.setMessageHandler.mock.calls[ws.setMessageHandler.mock.calls.length - 1]?.[0] as
    | Handler
    | undefined
  if (!handler) throw new Error('state handler 未注册')
  return { game, send: handler }
}

const SKIP = { action: 'reveal_trump', cards: [], label: '不亮主' }
const REVEAL = {
  action: 'reveal_trump',
  cards: ['S7#0'],
  label: '亮主 ♠7（黑桃）',
  count: 1,
  suit: 'S',
  no_trump: false
}

function snapshot(extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    room: { rule_family_code: 'shuangkou' },
    self_seat: 0,
    seats: [],
    hand: [],
    legal: { actions: [] },
    status: 'playing',
    phase: 'bid',
    turn: null,
    bid: null,
    ...extra
  }
}

function bidWindow(extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    open: true,
    seats: [0, 1, 2, 3],
    submitted: [],
    pending: [0, 1, 2, 3],
    bids: [],
    deadline: null,
    ...extra
  }
}

function submittedEntry(seat: number, mode = 'skip', label = '不亮主'): Record<string, unknown> {
  return {
    seat,
    action: 'reveal_trump',
    mode,
    cards: mode === 'skip' ? [] : ['S7#0'],
    suit: mode === 'skip' ? null : 'S',
    count: mode === 'skip' ? 0 : 1,
    no_trump: false,
    label
  }
}

describe('U8 store：亮主竞拍', () => {
  beforeEach(() => {
    ws.sendMessage.mockClear()
    ws.openSocket.mockClear()
  })

  it('event.bid_opened 初始化亮主窗口（pending 四席、共享 deadline、turn=null）', () => {
    const { game, send } = setup()
    send('state.snapshot', snapshot(), 1)
    const deadline = Date.now() / 1000 + 30
    send(
      'event.bid_opened',
      { seats: [0, 1, 2, 3], level_no: 7, deck_count: 2, no_trump_enabled: true, deadline },
      2
    )
    expect(game.bidView).toEqual({
      open: true,
      seats: [0, 1, 2, 3],
      submitted: [],
      pending: [0, 1, 2, 3],
      bids: [],
      deadline
    })
    expect(game.turn).toBeNull()
    expect(game.bidSubmittedSeats).toEqual([])
    expect(game.bidPendingSeats).toEqual([0, 1, 2, 3])
    expect(game.bidDeadlineSeconds).not.toBeNull()
    expect(game.bidDeadlineSeconds!).toBeGreaterThan(0)
    game.leaveRoom()
  })

  it('event.bid_submitted 实时写入 submitted/pending/bids（含 skip 广播）', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({ bid: bidWindow({ deadline: Date.now() / 1000 + 30 }) }),
      1
    )
    send(
      'event.bid_submitted',
      {
        seat: 1,
        ...submittedEntry(1, 'reveal', '亮主 ♠7（黑桃）'),
        submitted_seats: [1],
        pending_seats: [0, 2, 3]
      },
      2
    )
    expect(game.bidView?.submitted).toEqual([1])
    expect(game.bidView?.pending).toEqual([0, 2, 3])
    expect(game.bidView?.bids).toHaveLength(1)
    expect(game.bidView?.bids[0]).toMatchObject({
      seat: 1,
      mode: 'reveal',
      suit: 'S',
      label: '亮主 ♠7（黑桃）'
    })

    send(
      'event.bid_submitted',
      {
        seat: 2,
        ...submittedEntry(2, 'skip', '不亮主'),
        submitted_seats: [1, 2],
        pending_seats: [0, 3]
      },
      3
    )
    expect(game.bidView?.submitted).toEqual([1, 2])
    expect(game.bidView?.pending).toEqual([0, 3])
    expect(game.bidView?.bids).toHaveLength(2)
    expect(game.bidView?.bids[1]).toMatchObject({
      seat: 2,
      mode: 'skip',
      cards: [],
      label: '不亮主'
    })

    // 同一座位的事件重发不重复累加公开提交
    send(
      'event.bid_submitted',
      {
        seat: 2,
        ...submittedEntry(2, 'skip', '不亮主'),
        submitted_seats: [1, 2],
        pending_seats: [0, 3]
      },
      4
    )
    expect(game.bidView?.bids).toHaveLength(2)
    game.leaveRoom()
  })

  it('turn=null 时亮主仍可操作；本人提交后立即不可再改', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        turn: null,
        bid: bidWindow(),
        legal: { actions: [REVEAL, SKIP] }
      }),
      1
    )
    expect(game.isMyTurn).toBe(false)
    expect(game.canBid).toBe(true)
    expect(game.myBidSubmitted).toBe(false)

    ws.sendMessage.mockClear()
    expect(game.bid(SKIP)).toBe(true)
    expect(ws.sendMessage).toHaveBeenCalledWith('game.action', {
      action: 'reveal_trump',
      cards: []
    })
    expect(game.myBidSubmitted).toBe(true)
    expect(game.canBid).toBe(false)
    expect(game.bidSubmittedSeats).toEqual([0])
    expect(game.bidPendingSeats).toEqual([1, 2, 3])

    // 已提交后即使旧 legal 还在，也不能再次发出动作
    ws.sendMessage.mockClear()
    expect(game.bid(REVEAL)).toBe(false)
    expect(ws.sendMessage).not.toHaveBeenCalled()
    game.leaveRoom()
  })

  it('event.bid_submitted 确认本人提交后按钮消失（legal 变空）', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({ bid: bidWindow(), legal: { actions: [SKIP] } }),
      1
    )
    game.bid(SKIP)
    expect(game.myBidSubmitted).toBe(true)
    send(
      'event.bid_submitted',
      {
        seat: 0,
        ...submittedEntry(0, 'skip', '不亮主'),
        submitted_seats: [0],
        pending_seats: [1, 2, 3]
      },
      2
    )
    send(
      'state.snapshot',
      snapshot({
        bid: bidWindow({ submitted: [0], pending: [1, 2, 3], bids: [submittedEntry(0)] }),
        legal: { actions: [] }
      }),
      3
    )
    expect(game.bidView?.submitted).toEqual([0])
    expect(game.legalBids).toEqual([])
    expect(game.canBid).toBe(false)
    expect(game.myBidSubmitted).toBe(true)
    game.leaveRoom()
  })

  it('event.trump_declared 最终一次：记录服务端字段、清空 bid、重复事件不再接收', () => {
    const { game, send } = setup()
    send('state.snapshot', snapshot({ bid: bidWindow() }), 1)
    send(
      'event.trump_declared',
      {
        seat: 2,
        mode: 'counter',
        suit: 'H',
        no_trump: false,
        cards: ['H7#0', 'H7#1'],
        level_no: 7,
        label: '亮一对 ♥7（红桃）'
      },
      2
    )
    expect(game.bidView).toBeNull()
    expect(game.trumpDeclaration).toEqual({
      seat: 2,
      mode: 'counter',
      suit: 'H',
      no_trump: false,
      cards: ['H7#0', 'H7#1'],
      level_no: 7,
      label: '亮一对 ♥7（红桃）'
    })
    const bannerId = game.banner?.id
    const bannerText = game.banner?.text || ''
    send(
      'event.trump_declared',
      {
        seat: 1,
        mode: 'reveal',
        suit: 'S',
        no_trump: false,
        cards: ['S7#0'],
        level_no: 7,
        label: '第二次不应覆盖'
      },
      3
    )
    expect(game.trumpDeclaration?.seat).toBe(2)
    expect(game.trumpDeclaration?.label).toBe('亮一对 ♥7（红桃）')
    expect(game.banner?.id).toBe(bannerId)
    expect(game.banner?.text).toBe(bannerText)
    game.leaveRoom()
  })

  it('刷新/重连由快照 bid 恢复；缺失/null 降级；快照覆盖本地乐观提交', () => {
    const { game, send } = setup()
    game.snapshot = snapshot() as never
    const deadline = Date.now() / 1000 + 40
    send(
      'state.snapshot',
      snapshot({
        self_seat: 1,
        turn: null,
        bid: bidWindow({
          submitted: [0, 2],
          pending: [1, 3],
          bids: [submittedEntry(0, 'reveal', '亮主 ♠7（黑桃）'), submittedEntry(2, 'skip')],
          deadline
        })
      }),
      1
    )
    expect(game.bidView?.submitted).toEqual([0, 2])
    expect(game.bidView?.pending).toEqual([1, 3])
    expect(game.bidView?.bids.map((item) => item.label)).toEqual(['亮主 ♠7（黑桃）', '不亮主'])
    expect(game.bidDeadlineSeconds!).toBeGreaterThan(0)
    expect(game.myBidSubmitted).toBe(false)
    expect(game.bidSubmittedSeats).toEqual([0, 2])
    expect(game.bidPendingSeats).toEqual([1, 3])

    // 本地乐观提交后被服务端快照（本人未在 submitted）覆盖回未提交
    game.bid(SKIP)
    expect(game.myBidSubmitted).toBe(true)
    send(
      'state.snapshot',
      snapshot({
        self_seat: 1,
        bid: bidWindow({ submitted: [0, 2], pending: [1, 3] }),
        legal: { actions: [SKIP] }
      }),
      2
    )
    expect(game.myBidSubmitted).toBe(false)

    // 非亮主阶段/老快照无 bid → null 降级
    send('state.snapshot', snapshot({ phase: 'play', bid: null }), 3)
    expect(game.bidView).toBeNull()
    expect(game.bidSubmittedSeats).toEqual([])
    expect(game.canBid).toBe(false)
    game.leaveRoom()
  })

  it('event.phase_changed 的 turn_seat=null 不被转成座位 0', () => {
    const { game, send } = setup()
    send('state.snapshot', snapshot({ phase: 'deal', turn: 0 }), 1)
    send(
      'event.phase_changed',
      { phase: 'bid', turn_seat: null, deadline: Date.now() / 1000 + 20 },
      2
    )
    expect(game.phase).toBe('bid')
    expect(game.turn).toBeNull()
    expect(game.isMyTurn).toBe(false)
    game.leaveRoom()
  })

  it('其他族/阶段：无 bid 时 isMyTurn 逻辑不受影响', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        room: { rule_family_code: 'gongzhu' },
        phase: 'play',
        turn: 0,
        bid: null
      }),
      1
    )
    expect(game.isMyTurn).toBe(true)
    expect(game.canBid).toBe(false)
    game.leaveRoom()
  })
})
