/**
 * U3：摊牌区只显示最后一轮（05 §4.5.5）。
 *
 * 覆盖：当前墩有动作显示当前墩、当前墩清空后退回最近一墩；掼蛋「过」替换该席
 * 更早出牌；新一墩整墩替换；整局累计 exposed 不再铺牌；专属行（明亮/分牌/贡牌/底牌）
 * 不混入最后一轮且不被最后一轮清掉；无容纳折叠与横向滚动。
 */
import { createSSRApp, h } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { describe, expect, it } from 'vitest'

import type { ExposedView, SeatView, TributeView, TrickView } from '../../../types'
import ExposedZone from '../ExposedZone.vue'

function seat(seatIndex: number, name: string, extra: Partial<SeatView> = {}): SeatView {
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
    spectator_count: 0,
    ...extra
  }
}

const SEATS = [seat(0, '玩家0'), seat(1, '玩家1'), seat(2, '玩家2'), seat(3, '玩家3')]

const EMPTY_EXPOSED: ExposedView = {
  played_by_seat: [[], [], [], []],
  captured_by_seat: [[], [], [], []],
  played_counts: [0, 0, 0, 0],
  captured_counts: [0, 0, 0, 0],
  score_cards: []
}

function trick(extra: Partial<TrickView> = {}): TrickView {
  return { trick_no: 1, lead_seat: 0, plays: [], passed: [], ...extra }
}

function render(props: Record<string, unknown>): Promise<string> {
  return renderToString(
    createSSRApp({
      render: () =>
        h(ExposedZone, {
          seats: SEATS,
          lookSeat: 0,
          exposed: EMPTY_EXPOSED,
          ...props
        } as never)
    })
  )
}

describe('U3 ExposedZone：只显示最后一轮', () => {
  it('当前墩有动作时显示当前墩，而不是上一墩', async () => {
    const html = await render({
      trick: trick({
        trick_no: 2,
        plays: [{ seat: 1, cards: ['S3#0'] }]
      }),
      lastTrick: trick({
        trick_no: 1,
        winner_seat: 0,
        plays: [{ seat: 0, cards: ['H9#0'] }]
      })
    })
    expect(html).toContain('黑桃3')
    expect(html).not.toContain('红桃9')
    expect(html).toContain('本轮出 1 张')
  })

  it('当前墩为空时退回最近一墩（lastTrick）', async () => {
    const html = await render({
      trick: trick({ trick_no: 2, plays: [], passed: [] }),
      lastTrick: trick({
        trick_no: 1,
        winner_seat: 1,
        plays: [{ seat: 1, cards: ['D8#0'] }]
      })
    })
    expect(html).toContain('方片8')
    expect(html).toContain('本轮出 1 张')
  })

  it('掼蛋已过座位显示「过」，不显示其更早出牌', async () => {
    const html = await render({
      trick: trick({
        trick_no: 3,
        plays: [
          { seat: 1, cards: ['H9#0'] },
          { seat: 0, cards: ['S3#0'] }
        ],
        passed: [1]
      })
    })
    expect(html).not.toContain('红桃9')
    expect(html).toContain('黑桃3')
    expect(html).toContain('exposed-pass')
    expect(html).toContain('· 过')
    expect(html).toContain('本轮出 1 张')
    // 过牌座位不渲染牌面，只有一个「过」标记
    expect(html.match(/exposed-pass/g)).toHaveLength(1)
  })

  it('新一墩首个出牌到达即整墩替换，旧墩不再出现', async () => {
    const html = await render({
      trick: trick({
        trick_no: 4,
        plays: [{ seat: 2, cards: ['C5#0'] }]
      }),
      lastTrick: trick({
        trick_no: 3,
        winner_seat: 2,
        plays: [{ seat: 0, cards: ['H7#0'] }]
      })
    })
    expect(html).toContain('梅花5')
    expect(html).not.toContain('红桃7')
  })

  it('整局累计 exposed 的已出/已收牌面不再铺在牌桌，无容量折叠', async () => {
    const html = await render({
      trick: trick({
        trick_no: 2,
        plays: [{ seat: 0, cards: ['S3#0'] }]
      }),
      exposed: {
        played_by_seat: [['C2#0'], ['H2#0'], [], []],
        captured_by_seat: [['D2#0'], [], [], []],
        played_counts: [1, 1, 0, 0],
        captured_counts: [1, 0, 0, 0],
        score_cards: [{ seat: 0, card: 'S5#0', kind: 'point', label: '5', points: 5 }]
      }
    })
    expect(html).toContain('黑桃3')
    expect(html).not.toContain('梅花2')
    expect(html).not.toContain('红桃2')
    expect(html).not.toContain('方片2')
    expect(html).not.toContain('黑桃5')
    expect(html).not.toContain('exposed-folded')
  })

  it('拱猪明亮牌单独成行、暗亮只计数；分牌按收到者标注', async () => {
    const html = await render({
      seats: [
        seat(0, '玩家0', { reveal: { bright: 2, dim: 1 }, bright_cards: ['SQ#0'] }),
        seat(1, '玩家1'),
        seat(2, '玩家2'),
        seat(3, '玩家3')
      ],
      exposed: {
        ...EMPTY_EXPOSED,
        score_cards: [
          { seat: 1, card: 'SQ#0', kind: 'pig', label: '猪', points: -100 }
        ]
      }
    })
    expect(html).toContain('黑桃Q')
    expect(html).toContain('明亮：亮出牌面')
    expect(html).toContain('暗 ×1')
    expect(html).toContain('score-chip')
    expect(html).toContain('收到者：玩家1')
    expect(html).toContain('exposed-extras')
  })

  it('掼蛋贡牌/还贡与双扣底牌按归属显示，不混入最后一轮', async () => {
    const tribute: TributeView = {
      mode: 'single',
      pairs: [{ from_seat: 1, to_seat: 0 }],
      resisted: false,
      first_lead: 0,
      tributed: [{ from_seat: 1, to_seat: 0, card: 'S5#0' }],
      returned: [{ from_seat: 0, to_seat: 1, card: 'C6#0' }]
    }
    const html = await render({
      tribute,
      bottomCards: ['H2#0'],
      dealerSeat: 2,
      trick: trick({
        trick_no: 2,
        plays: [{ seat: 3, cards: ['D4#0'] }]
      })
    })
    expect(html).toContain('进贡到手')
    expect(html).toContain('还贡到手')
    expect(html).toContain('底牌（结算公开）')
    expect(html).toContain('exposed-extras')
    expect(html).toContain('方片4')
  })
})
