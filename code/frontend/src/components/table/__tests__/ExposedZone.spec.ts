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
  it('掼蛋接风：新一墩首手未出时在接风领出位的昵称旁显示「· 接风」', async () => {
    const html = await render({
      trick: trick({ trick_no: 8, lead_seat: 1, relay_seat: 1, plays: [], passed: [] })
    })
    expect(html).toContain('· 接风')
    expect(html).toContain('exposed-relay')
  })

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

  it('摊牌小牌自动走左上 1/4 角标模式', async () => {
    const html = await render({
      trick: trick({
        trick_no: 2,
        plays: [{ seat: 1, cards: ['S3#0'] }]
      })
    })
    expect(html).toContain('w-[200%]')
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
      family: 'gongzhu',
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
      open: true,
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

  it('贡牌阶段结束后贡牌/还贡不再常驻牌桌（专属行与角标都收起）', async () => {
    const tribute: TributeView = {
      mode: 'single',
      pairs: [{ from_seat: 1, to_seat: 0 }],
      resisted: false,
      first_lead: 0,
      open: false,
      tributed: [{ from_seat: 1, to_seat: 0, card: 'S5#0' }],
      returned: [{ from_seat: 0, to_seat: 1, card: 'C6#0' }]
    }
    const html = await render({
      tribute,
      trick: trick({
        trick_no: 2,
        plays: [{ seat: 0, cards: ['S5#0'] }]
      })
    })
    expect(html).toContain('黑桃5') // 贡牌本身仍可作为普通出牌显示
    expect(html).not.toContain('进贡到手')
    expect(html).not.toContain('还贡到手')
    expect(html).not.toContain('梅花6')
  })
})

describe('U4 ExposedZone：拱猪自家「我的收获」独立行', () => {
  /** 固定牌例：自家收到 红桃K/Q/10、猪 SQ、羊 DJ、变压器 C10 + 非分牌 S3；他家收到 红桃A */
  const U4_EXPOSED: ExposedView = {
    played_by_seat: [[], ['HA#0'], [], []],
    captured_by_seat: [
      ['HK#0', 'HQ#0', 'H10#0', 'SQ#0', 'DJ#0', 'C10#0', 'S3#0'],
      ['HA#0'],
      [],
      []
    ],
    played_counts: [0, 1, 0, 0],
    captured_counts: [7, 1, 0, 0],
    score_cards: [
      { seat: 0, card: 'HK#0', kind: 'heart', label: '红桃K', points: -40 },
      { seat: 0, card: 'HQ#0', kind: 'heart', label: '红桃Q', points: -30 },
      { seat: 0, card: 'H10#0', kind: 'heart', label: '红桃10', points: -10 },
      { seat: 0, card: 'SQ#0', kind: 'pig', label: '猪', points: -100 },
      { seat: 0, card: 'DJ#0', kind: 'sheep', label: '羊', points: 100 },
      { seat: 0, card: 'C10#0', kind: 'transformer', label: '变压器', points: 0 },
      { seat: 1, card: 'HA#0', kind: 'heart', label: '红桃A', points: -50 }
    ]
  }

  function selfAndHarvest(html: string): { self: string; harvest: string; play: string } {
    const selfStart = html.indexOf('exposed-self')
    const selfEnd = html.indexOf('exposed-right')
    const self = html.slice(selfStart, selfEnd)
    const harvestStart = self.indexOf('exposed-harvest')
    const harvest = self.slice(harvestStart)
    const playStart = self.indexOf('exposed-cards')
    const play = playStart >= 0 ? self.slice(playStart, harvestStart) : ''
    return { self, harvest, play }
  }

  it('只渲染自家已收分牌，分值保留在 aria-label、牌面不再叠角标，非分牌不出现', async () => {
    const html = await render({
      family: 'gongzhu',
      exposed: U4_EXPOSED,
      trick: trick({ trick_no: 2, plays: [{ seat: 0, cards: ['C2#0'] }] }),
      seats: [
        seat(0, '玩家0', { reveal: { bright: 0, dim: 1 } }),
        seat(1, '玩家1'),
        seat(2, '玩家2'),
        seat(3, '玩家3')
      ]
    })
    const { self, harvest, play } = selfAndHarvest(html)
    expect(html).toContain('exposed-harvest')
    expect(harvest).toContain('我的收获')
    // 自家分牌牌面与中文 aria-label（牌名 + 分值）
    for (const label of ['黑桃Q', '方片J', '梅花10', '红桃K', '红桃Q', '红桃10']) {
      expect(harvest).toContain(label)
    }
    expect(harvest).toContain('aria-label="红桃K −40"')
    expect(harvest).toContain('aria-label="红桃Q −30"')
    expect(harvest).toContain('aria-label="红桃10 −10"')
    expect(harvest).toContain('aria-label="黑桃Q 猪 −100"')
    expect(harvest).toContain('aria-label="方片J 羊 +100"')
    expect(harvest).toContain('aria-label="梅花10 变压器"')
    // 分牌已单独成行：牌面不再叠分值角标，分值仍留在 aria-label 供读屏
    expect(harvest).not.toContain('data-sign=')
    expect(harvest).not.toContain('score-chip')
    expect(harvest).not.toContain('基础分')
    expect(harvest).not.toContain('>变<')
    // 非分牌不进收获行；暗亮只计数、不泄露牌面
    expect(harvest).not.toContain('黑桃3')
    expect(self).toContain('暗 ×1')
    expect(html).not.toContain('红桃2')
    // 与本轮出牌分行：出牌行只有本轮打出的梅花2，分牌不同时出现在出牌行
    expect(play).toContain('梅花2')
    expect(play).not.toContain('红桃K')
    // 他家分牌按收到者显示在对方方位，不误归到自家收获行
    expect(html).toContain('红桃A')
    expect(html).toContain('aria-label="红桃A −50"')
    expect(harvest).not.toContain('红桃A')
    expect(harvest).not.toContain('玩家1')
  })

  it('明亮分牌保留「亮」且不在明亮专属行重复渲染', async () => {
    const html = await render({
      family: 'gongzhu',
      exposed: U4_EXPOSED,
      seats: [
        seat(0, '玩家0', { reveal: { bright: 1, dim: 0 }, bright_cards: ['SQ#0'] }),
        seat(1, '玩家1'),
        seat(2, '玩家2'),
        seat(3, '玩家3')
      ]
    })
    const { self, harvest, play } = selfAndHarvest(html)
    expect(harvest).toContain('明亮：亮出牌面')
    expect(harvest).toContain('aria-label="黑桃Q 猪 −100"')
    // 已被自家收进收获行的分牌不再出现在 extras 明亮行，避免同一张牌两行重复
    expect(self.slice(self.indexOf('exposed-extras')).includes('黑桃Q')).toBe(false)
    expect(play).not.toContain('黑桃Q')
  })

  it('升级(双扣)/掼蛋不渲染分牌行与收获行（视觉只属于拱猪）', async () => {
    for (const family of ['shuangkou', 'guandan']) {
      const html = await render({
        family,
        exposed: {
          ...EMPTY_EXPOSED,
          score_cards: [
            { seat: 0, card: 'SQ#0', kind: 'pig', label: '猪', points: -100 },
            { seat: 1, card: 'HK#0', kind: 'heart', label: '红桃K', points: -40 }
          ]
        }
      })
      expect(html).not.toContain('exposed-harvest')
      expect(html).not.toContain('exposed-score-row')
      expect(html).not.toContain('score-chip')
      expect(html).not.toContain('score-row-label')
      expect(html).not.toContain('data-row="harvest"')
      expect(html).not.toContain('黑桃Q')
      expect(html).not.toContain('红桃K')
    }
  })
})

describe('U5 ExposedZone：手机 compact 单行 + 专属行', () => {
  const COMPACT_EXPOSED: ExposedView = {
    played_by_seat: [[], [], [], []],
    captured_by_seat: [[], [], [], []],
    played_counts: [0, 0, 0, 0],
    captured_counts: [0, 0, 0, 0],
    score_cards: [
      { seat: 0, card: 'HK#0', kind: 'heart', label: '红桃K', points: -40 },
      { seat: 0, card: 'SQ#0', kind: 'pig', label: '猪', points: -100 },
      { seat: 1, card: 'HA#0', kind: 'heart', label: '红桃A', points: -50 }
    ]
  }

  it('compact 渲染单行摊牌、掼蛋过标记与专属行（我的收获 + 他家分牌）', async () => {
    const html = await render({
      layout: 'compact',
      family: 'gongzhu',
      cardWidth: 44,
      exposed: COMPACT_EXPOSED,
      trick: trick({
        trick_no: 3,
        plays: [
          { seat: 0, cards: ['C2#0'] },
          { seat: 1, cards: ['H9#0'] }
        ],
        passed: [2]
      })
    })
    expect(html).toContain('exposed-zone-compact')
    expect(html).toContain('exposed-line')
    expect(html).toContain('exposed-compact-strip')
    expect(html).toContain('exposed-pass')
    expect(html).toContain('过')
    expect(html).toContain('我的收获')
    expect(html).toContain('exposed-harvest')
    expect(html).toContain('exposed-score-row')
    expect(html).toContain('红桃A')
    expect(html).toContain('aria-label="红桃A −50"')
    // 只保留最后一轮 + 专属行，不再出现累计铺牌/容量折叠
    expect(html).not.toContain('exposed-folded')
    expect(html.match(/exposed-pass/g)).toHaveLength(1)
  })

  it('compact 没有专属牌时不渲染专属行', async () => {
    const html = await render({
      layout: 'compact',
      trick: trick({ plays: [{ seat: 1, cards: ['S3#0'] }] })
    })
    expect(html).toContain('exposed-zone-compact')
    expect(html).toContain('exposed-line')
    expect(html).not.toContain('exposed-compact-strip')
  })

  it('compact 的贡牌/还贡/底牌进专属行，不与最后一轮混排', async () => {
    const tribute: TributeView = {
      mode: 'single',
      pairs: [{ from_seat: 1, to_seat: 0 }],
      resisted: false,
      first_lead: 0,
      open: true,
      tributed: [{ from_seat: 1, to_seat: 0, card: 'S5#0' }],
      returned: [{ from_seat: 0, to_seat: 1, card: 'C6#0' }]
    }
    const html = await render({
      layout: 'compact',
      cardWidth: 44,
      tribute,
      bottomCards: ['H2#0'],
      dealerSeat: 2,
      trick: trick({ trick_no: 2, plays: [{ seat: 3, cards: ['D4#0'] }] })
    })
    expect(html).toContain('exposed-zone-compact')
    expect(html).toContain('exposed-compact-strip')
    expect(html).toContain('exposed-compact-extras')
    expect(html).toContain('进贡到手')
    expect(html).toContain('还贡到手')
    expect(html).toContain('底牌（结算公开）')
    expect(html).toContain('方片4')
  })
})
