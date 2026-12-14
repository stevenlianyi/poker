/**
 * 手牌折叠态浅扇与排序 chip（05 §4.5.4；改正 #8、#9）。
 *
 * 用服务端渲染校验 DOM 结构：重复牌最多 2 张浅扇 + `×N` 角标、
 * 升级(双扣) 才有「主牌」chip、数量角标的无障碍文案是中文牌名。
 */
import { createSSRApp, h } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { describe, expect, it } from 'vitest'

import type { TrumpView } from '../../../types'
import HandCards from '../HandCards.vue'

const TRUMP: TrumpView = {
  mode: 'suit',
  no_trump: false,
  level: 7,
  level_label: '7',
  suit: 'S',
  suit_name: '黑桃',
  suit_glyph: '♠',
  level_as_trump: false,
  trump_count: 18
}

function render(props: Record<string, unknown>): Promise<string> {
  return renderToString(
    createSSRApp({
      render: () => h(HandCards, { cards: [], ...props } as never)
    })
  )
}

describe('HandCards 折叠态浅扇（改正 #9）', () => {
  it('同一 key 的两张牌渲染 2 张浅扇 + ×2 角标', async () => {
    const html = await render({ cards: ['S9#0', 'S9#1', 'H5#0'] })
    expect(html).toContain('hand-fan-back')
    expect(html).toContain('hand-fan-front')
    expect(html).toContain('×2')
    // 数量角标仍可点展开，无障碍文案用中文牌名与张数
    expect(html).toContain('黑桃9 共 2 张，点击展开')
  })

  it('单张牌不渲染浅扇，也不渲染数量角标', async () => {
    const html = await render({ cards: ['S9#0'] })
    expect(html).not.toContain('hand-fan-back')
    expect(html).not.toContain('hand-count')
  })

  it('四张同键也只错开 2 张，角标保留 ×4', async () => {
    const html = await render({ cards: ['S9#0', 'S9#1', 'S9#2', 'S9#3'] })
    expect((html.match(/role="img"/g) || []).length).toBe(2)
    expect(html).toContain('×4')
    expect(html).toContain('黑桃9 共 4 张')
  })
})

describe('HandCards 排序 chip（改正 #8）', () => {
  it('升级(双扣) 有 trump 段时出现「主牌 / 点数 / 花色」三档', async () => {
    const html = await render({ cards: ['S9#0'], trump: TRUMP, sortMode: 'trump' })
    expect(html).toContain('主牌')
    expect(html).toContain('点数')
    expect(html).toContain('花色')
  })

  it('拱猪/掼蛋没有 trump 段时不显示「主牌」档', async () => {
    const html = await render({ cards: ['S9#0'], sortMode: 'rank' })
    expect(html).not.toContain('>主牌<')
  })

  it('主牌档下主牌金框与排序都生效（主花色靠左）', async () => {
    const html = await render({
      cards: ['H3#0', 'S3#0', 'JOKER_BIG#0'],
      trump: TRUMP,
      sortMode: 'trump'
    })
    const keys = [...html.matchAll(/data-hand-card[\s\S]*?aria-label="([^"]+)"/g)].map(
      (item) => item[1]
    )
    expect(keys[0]).toBe('黑桃3')
    expect(keys[keys.length - 1]).toBe('红桃3')
  })
})
