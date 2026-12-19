/**
 * 座位徽标：掼蛋本局名次（已出完）与报牌阈值。
 *
 * 快照 `seats[].rank` / `report` 由服务端透传；名次 > 0 即已出完，
 * 座位卡必须显示「已出完 · <名次>」而不是只在数据里存在。
 */
import { createSSRApp, h } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { describe, expect, it } from 'vitest'

import type { SeatView } from '../../../types'
import SeatBox from '../SeatBox.vue'

function seat(extra: Partial<SeatView> = {}): SeatView {
  return {
    seat: 3,
    occupied: true,
    login_id: 'u3',
    display_name: '柏瑞琴',
    is_host: false,
    is_guest: false,
    team_no: 1,
    ready: true,
    connected: true,
    hand_count: 0,
    reveal: { bright: 0, dim: 0 },
    bright_cards: [],
    round_score: 0,
    total_score: 2,
    spectator_count: 0,
    ...extra
  }
}

function render(props: Record<string, unknown>): Promise<string> {
  return renderToString(
    createSSRApp({
      render: () => h(SeatBox, { seat: seat(), position: 'left', ...props } as never)
    })
  )
}

describe('SeatBox 已出完 / 报牌徽标', () => {
  it('rank=1 显示「已出完 · 上游」，aria 也带已出完', async () => {
    const html = await render({ seat: seat({ rank: 1 }), position: 'top' })
    expect(html).toContain('已出完 · 上游')
    expect(html).toContain('已出完，上游')
  })

  it('report=true 显示「报 N」', async () => {
    const html = await render({ seat: seat({ hand_count: 7, report: true }) })
    expect(html).toContain('报 7')
  })

  it('未出完（rank=0）不显示已出完徽标', async () => {
    const html = await render({ seat: seat({ rank: 0 }) })
    expect(html).not.toContain('已出完')
  })
})
