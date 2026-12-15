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
    game.leaveRoom()
  })
})
