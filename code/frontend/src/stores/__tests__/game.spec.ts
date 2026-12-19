// @vitest-environment jsdom
/**
 * U3：最近一墩与掼蛋「过」的 store 口径（04 §9.6、05 §4.5.5）。
 *
 * 覆盖：快照 normalize 读取 `last_trick` / `trick.passed`；`event.passed` 记入当前墩；
 * `event.trick_settled` 把当前墩 `passed` 带进 `lastTrick` 并清空当前墩；
 * 新一墩首个 `event.played` 整墩替换；快照 `last_trick` 可作重连兜底。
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

function snapshot(extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    room: { rule_family_code: 'guandan' },
    self_seat: 0,
    seats: [],
    hand: [],
    legal: { actions: [] },
    status: 'playing',
    phase: 'play',
    trick: null,
    ...extra
  }
}

function trick(extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    trick_no: 1,
    lead_seat: 0,
    plays: [{ seat: 0, cards: ['S3#0'] }],
    passed: [],
    ...extra
  }
}

describe('U3 store：最近一墩（last_trick）与过牌', () => {
  beforeEach(() => {
    ws.sendMessage.mockClear()
    ws.openSocket.mockClear()
  })

  it('快照 normalize 读取 last_trick 与 trick.passed', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        trick: trick({ trick_no: 3, passed: [1] }),
        last_trick: {
          trick_no: 2,
          lead_seat: 1,
          winner_seat: 1,
          winner_team_no: 1,
          points: 0,
          plays: [{ seat: 1, cards: ['S4#0'] }],
          passed: [2, 0]
        }
      }),
      1
    )
    expect(game.trick?.passed).toEqual([1])
    expect(game.trick?.plays).toEqual([{ seat: 0, cards: ['S3#0'] }])
    expect(game.recentTrick?.trick_no).toBe(2)
    expect(game.recentTrick?.passed).toEqual([0, 2])
    game.leaveRoom()
  })

  it('event.passed 把座位加入当前墩 passed；event.played 清零本轮过标记', () => {
    const { game, send } = setup()
    send('state.snapshot', snapshot({ trick: trick({ trick_no: 2 }) }), 1)
    send('event.passed', { seat: 1 }, 2)
    expect(game.trick?.passed).toEqual([1])
    expect(game.trick?.plays).toEqual([{ seat: 0, cards: ['S3#0'] }])

    send('event.played', { seat: 2, cards: ['S4#0'], hand_count: 5 }, 3)
    expect(game.trick?.passed).toEqual([])
    expect(game.trick?.plays).toEqual([
      { seat: 0, cards: ['S3#0'] },
      { seat: 2, cards: ['S4#0'] }
    ])
    game.leaveRoom()
  })

  it('event.trick_settled 把当前墩 passed 带进 lastTrick，并清空当前墩', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        trick: trick({
          trick_no: 5,
          plays: [
            { seat: 0, cards: ['S3#0'] },
            { seat: 1, cards: ['S5#0'] }
          ],
          passed: [2, 3]
        })
      }),
      1
    )
    send(
      'event.trick_settled',
      {
        trick_no: 5,
        lead_seat: 0,
        winner_seat: 1,
        winner_team_no: 1,
        points: 0,
        cards: [
          { seat: 0, cards: ['S3#0'] },
          { seat: 1, cards: ['S5#0'] }
        ]
      },
      2
    )
    expect(game.lastTrick?.passed).toEqual([2, 3])
    expect(game.lastTrick?.winner_team_no).toBe(1)
    expect(game.lastTrick?.plays).toHaveLength(2)
    expect(game.trick?.trick_no).toBe(6)
    expect(game.trick?.plays).toEqual([])
    expect(game.trick?.passed).toEqual([])
    expect(game.recentTrick?.trick_no).toBe(5)

    // 新一墩首个 event.played 到来即整墩替换（旧墩不再留在 trick.plays）
    send('event.played', { seat: 1, cards: ['D6#0'], hand_count: 4 }, 3)
    expect(game.trick?.plays).toEqual([{ seat: 1, cards: ['D6#0'] }])
    expect(game.trick?.passed).toEqual([])
    game.leaveRoom()
  })

  it('刷新/重连以快照 last_trick 作为最近一墩兜底（含 null 清空）', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        trick: null,
        last_trick: {
          trick_no: 7,
          lead_seat: 2,
          winner_seat: 2,
          winner_team_no: 0,
          points: 0,
          plays: [{ seat: 2, cards: ['H8#0'] }],
          passed: [1, 3]
        }
      }),
      1
    )
    expect(game.recentTrick?.trick_no).toBe(7)
    expect(game.recentTrick?.plays).toEqual([{ seat: 2, cards: ['H8#0'] }])
    expect(game.recentTrick?.passed).toEqual([1, 3])

    send('state.snapshot', snapshot({ trick: null, last_trick: null }), 2)
    expect(game.recentTrick).toBeNull()
    game.leaveRoom()
  })

  it('event.trick_settled 的下一墩首引优先 next_lead_seat（掼蛋接风）', () => {
    const { game, send } = setup()
    send('state.snapshot', snapshot({ trick: trick({ trick_no: 2 }) }), 1)
    send(
      'event.trick_settled',
      {
        trick_no: 2,
        lead_seat: 0,
        winner_seat: 0,
        winner_team_no: 0,
        points: 0,
        relay: true,
        next_lead_seat: 2,
        cards: [{ seat: 0, cards: ['S3#0'] }]
      },
      2
    )
    expect(game.trick?.lead_seat).toBe(2)
    expect(game.trick?.trick_no).toBe(3)
    expect(game.trick?.relay_seat).toBe(2)
    expect(game.relaySeat).toBe(2)
    send('event.played', { seat: 2, cards: ['S6#0'], hand_count: 1 }, 3)
    expect(game.relaySeat).toBeNull()
    expect(game.trick?.relay_seat).toBeNull()
    game.leaveRoom()
  })
})

describe('升级完全缺门：任选 N 张垫牌', () => {
  beforeEach(() => {
    ws.sendMessage.mockClear()
    ws.openSocket.mockClear()
  })

  it('openPlay（带 count）让整手牌可选，任意同张数组合直接提交（不再只限于枚举候选）', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        room: { rule_family_code: 'shuangkou' },
        hand: ['C6#0', 'C6#1', 'S7#0', 'H8#0'],
        legal: {
          actions: [
            {
              action: 'play',
              cards: [],
              count: 2,
              open: true,
              kind: 'discard',
              label: '出牌（任选 2 张）'
            }
          ]
        }
      }),
      1
    )
    expect(game.openPlay?.count).toBe(2)
    expect([...game.playableCards].sort()).toEqual(['C6#0', 'C6#1', 'H8#0', 'S7#0'])

    // 张数不符被拦下，不发 WS
    expect(game.play(['C6#0'])).toBe(false)
    expect(ws.sendMessage).not.toHaveBeenCalled()

    // 任选两张（散牌/对子都可以）
    expect(game.play(['C6#0', 'S7#0'])).toBe(true)
    expect(ws.sendMessage).toHaveBeenCalledWith('game.action', {
      action: 'play',
      cards: ['C6#0', 'S7#0']
    })
    game.leaveRoom()
  })

  it('没有 openPlay 时仍只提交服务端列出的具体组合', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        room: { rule_family_code: 'shuangkou' },
        hand: ['C6#0', 'C6#1', 'S7#0'],
        legal: {
          actions: [
            { action: 'play', cards: ['C6#0', 'C6#1'], kind: 'discard', label: '垫 梅花6 梅花6' }
          ]
        }
      }),
      1
    )
    expect(game.openPlay).toBeNull()
    expect(game.play(['C6#0', 'S7#0'])).toBe(false)
    expect(ws.sendMessage).not.toHaveBeenCalled()
    game.leaveRoom()
  })

  it('领出时 openPlay（不带 count）允许提交任意选择，由服务端判定/自动改小', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        room: { rule_family_code: 'shuangkou' },
        hand: ['SA#0', 'SK#0', 'S9#0', 'C6#0'],
        legal: {
          actions: [
            { action: 'play', cards: ['S9#0'], kind: 'single', label: '出 黑桃9' },
            { action: 'play', cards: [], open: true, kind: 'throw', label: '出牌' }
          ]
        }
      }),
      1
    )
    expect(game.openPlay?.label).toBe('出牌')
    // 主动提交 A♠K♠（不在具体候选里）——服务端会按甩牌判定，被管住时自动改出 K♠
    expect(game.play(['SA#0', 'SK#0'])).toBe(true)
    expect(ws.sendMessage).toHaveBeenCalledWith('game.action', {
      action: 'play',
      cards: ['SA#0', 'SK#0']
    })
    game.leaveRoom()
  })

  it('不带 count 的 open 只放开提交，亮暗提示仍取具体候选（掼蛋「3 个 6」场景）', () => {
    const { game, send } = setup()
    send(
      'state.snapshot',
      snapshot({
        room: { rule_family_code: 'guandan' },
        phase: 'play',
        hand: ['S6#0', 'H6#0', 'C6#0', 'D6#0', 'S2#0', 'H9#0'],
        legal: {
          actions: [
            {
              action: 'play',
              cards: ['S6#0', 'H6#0', 'C6#0'],
              kind: 'triple',
              label: '三同张 黑桃6 红桃6 梅花6'
            },
            { action: 'play', cards: [], open: true, label: '出牌' },
            { action: 'pass', cards: [], label: '过' }
          ]
        }
      }),
      1
    )
    // 提示只亮服务端具体候选里的牌，不因 open 把整手牌点亮
    expect([...game.playableCards].sort()).toEqual(['C6#0', 'H6#0', 'S6#0'])

    // 四张 6 里任取另三张（未出现在枚举候选里）→ open 兜底提交，由服务端判定
    expect(game.play(['H6#0', 'C6#0', 'D6#0'])).toBe(true)
    expect(ws.sendMessage).toHaveBeenCalledWith('game.action', {
      action: 'play',
      cards: ['H6#0', 'C6#0', 'D6#0']
    })
    game.leaveRoom()
  })
})
