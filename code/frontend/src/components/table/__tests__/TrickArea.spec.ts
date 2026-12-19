/**
 * U3：TrickArea「上一墩」条（05 §4.5.1 / §4.5.5）。
 *
 * 最近一墩优先用传入的 `lastTrick`（事件或快照 `last_trick`），赢家只认
 * `winner_seat`，绝不回退首引者；缺失时退回带 `winner_seat` 的当前 `trick`。
 */
import { createSSRApp, h } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { describe, expect, it } from 'vitest'

import type { SeatView } from '../../../types'
import TrickArea from '../TrickArea.vue'

function seat(seatIndex: number, name: string): SeatView {
  return {
    seat: seatIndex,
    occupied: true,
    login_id: `u${seatIndex}`,
    display_name: name,
    is_host: false,
    is_guest: false,
    team_no: null,
    ready: true,
    connected: true,
    hand_count: 5,
    reveal: { bright: 0, dim: 0 },
    bright_cards: [],
    round_score: 0,
    total_score: 0,
    spectator_count: 0
  }
}

const SEATS = [seat(0, '玩家0'), seat(1, '玩家1'), seat(2, '玩家2'), seat(3, '玩家3')]

function render(props: Record<string, unknown>): Promise<string> {
  return renderToString(
    createSSRApp({
      render: () =>
        h(TrickArea, {
          seats: SEATS,
          phase: 'play',
          status: 'playing',
          ...props
        } as never)
    })
  )
}

describe('U3 TrickArea 上一墩', () => {
  it('优先用 lastTrick，赢家只取 winner_seat（不取 lead_seat）', async () => {
    const html = await render({
      trick: { trick_no: 2, lead_seat: 1, plays: [] },
      lastTrick: {
        trick_no: 1,
        lead_seat: 1,
        winner_seat: 2,
        plays: [
          { seat: 1, cards: ['S3#0'] },
          { seat: 2, cards: ['S4#0'] }
        ]
      }
    })
    expect(html).toContain('上一墩')
    expect(html).toContain('玩家2')
    expect(html).toContain('收 2 张')
  })

  it('缺 lastTrick 时退回带 winner_seat 的 trick', async () => {
    const html = await render({
      trick: {
        trick_no: 2,
        lead_seat: 0,
        winner_seat: 3,
        plays: [{ seat: 3, cards: ['D8#0'] }]
      }
    })
    expect(html).toContain('玩家3')
    expect(html).toContain('收 1 张')
  })

  it('掼蛋接风：下一墩首手未出时显示「X 接风领出」', async () => {
    const html = await render({
      trick: { trick_no: 8, lead_seat: 1, relay_seat: 1, plays: [] },
      turn: 1,
      relaySeat: 1
    })
    expect(html).toContain('玩家1 接风领出')
    expect(html).not.toContain('玩家1 首引')
  })
})
