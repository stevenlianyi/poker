/**
 * 手牌竖列叠放（05 §4.5.4；改正 #12、#13）。
 *
 * 列模型用纯函数校验（同点数一列、排序档位、5 张上限与角标优先），
 * 组件用服务端渲染校验 DOM 结构、数量角标、展开态与中文 aria。
 */
import { createSSRApp, h } from 'vue'
import { renderToString } from '@vue/server-renderer'
import { describe, expect, it } from 'vitest'

import type { TrumpView } from '../../../types'
import { buildHandColumns, pickVisibleColumnIds } from '../../../utils/handColumns'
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

/** 取出所有 `[data-hand-card]` 按钮的 aria-label（按 DOM 顺序） */
function cardLabels(html: string): string[] {
  return [...html.matchAll(/<button[^>]*data-hand-card[^>]*>/g)].map((match) => {
    const label = /aria-label="([^"]*)"/.exec(match[0])
    return label ? label[1] : ''
  })
}

function buttonTag(html: string, id: string): string {
  const marker = `data-card-id="${id}"`
  const index = html.indexOf(marker)
  if (index < 0) return ''
  const start = html.lastIndexOf('<button', index)
  const end = html.indexOf('>', index)
  return html.slice(start, end + 1)
}

describe('手牌竖列列模型（改正 #12）', () => {
  it('点数档：同点数跨花色合列，列内按 ♠♥♣♦ 与副号排序', () => {
    const columns = buildHandColumns(
      ['D9#1', 'S9#1', 'H9#0', 'S9#0', 'C9#0', 'S5#0'],
      'rank',
      null
    )
    expect(columns).toHaveLength(2)
    expect(columns[0].ids).toEqual(['S9#0', 'S9#1', 'H9#0', 'C9#0', 'D9#1'])
    expect(columns[1].ids).toEqual(['S5#0'])
  })

  it('花色档：同点数不同花色不相邻，不成一列', () => {
    const columns = buildHandColumns(['H9#0', 'S9#0', 'D9#0', 'C9#0'], 'suit', null)
    expect(columns).toHaveLength(4)
    expect(columns.every((column) => column.ids.length === 1)).toBe(true)
  })

  it('主牌档：主花色级牌与副花色级牌按档位分开成列', () => {
    const columns = buildHandColumns(
      ['S7#0', 'H7#0', 'C7#0', 'D7#0', 'H3#0'],
      'trump',
      TRUMP
    )
    const spadeLevel = columns.find((column) => column.ids.includes('S7#0'))
    const otherLevels = columns.find((column) => column.ids.includes('H7#0'))
    expect(spadeLevel?.ids).toEqual(['S7#0'])
    expect(otherLevels?.ids).toEqual(['H7#0', 'C7#0', 'D7#0'])
    expect(columns.find((column) => column.ids.includes('H3#0'))?.ids).toEqual(['H3#0'])
  })

  it('超过 5 张时优先保留带状态角标的牌面，其余按列内顺序补足', () => {
    const ids = ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'C9#0', 'C9#1', 'D9#0', 'D9#1']
    const visible = pickVisibleColumnIds(ids, 5, (id) => id === 'D9#1')
    expect(visible).toHaveLength(5)
    expect(visible).toContain('D9#1')
    expect(visible).toEqual(['S9#0', 'S9#1', 'H9#0', 'H9#1', 'D9#1'])
  })
})

describe('HandCards 竖列渲染（改正 #13）', () => {
  it('同点数跨花色在同一竖列全部显示，不再出现浅扇与横向滚动类', async () => {
    const html = await render({ cards: ['S9#0', 'H9#0', 'C9#0', 'D9#0'] })
    expect(html).toContain('hand-columns')
    expect(html).toContain('hand-column-stack')
    expect(html).not.toContain('hand-fan')
    expect(html).not.toContain('hand-scroll')
    expect(html).not.toContain('hand-count')
    expect((html.match(/data-hand-card/g) || []).length).toBe(4)
    // 中文牌名 + 列总张数
    expect(html).toContain('aria-label="黑桃9，共 4 张"')
    expect(html).toContain('aria-label="方片9，共 4 张"')
  })

  it('单张牌不渲染数量角标', async () => {
    const html = await render({ cards: ['S9#0'] })
    expect(html).not.toContain('hand-count')
    expect(html).toContain('aria-label="黑桃9"')
  })

  it('6 张同点数只渲染 5 张牌面并显示 ×6 与可展开角标', async () => {
    const html = await render({
      cards: ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'C9#0', 'C9#1']
    })
    expect((html.match(/data-hand-card/g) || []).length).toBe(5)
    expect(html).toContain('×6')
    expect(html).toContain('aria-label="黑桃9 共 6 张，点击展开"')
    expect(html).toContain('aria-expanded="false"')
  })

  it('7 张同点数显示 ×7（N 为列总张数）', async () => {
    const html = await render({
      cards: ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'C9#0', 'C9#1', 'D9#0']
    })
    expect(html).toContain('×7')
    expect(html).toContain('aria-label="黑桃9 共 7 张，点击展开"')
  })

  it('折叠时优先露出带「亮」角标的牌面', async () => {
    const cards = ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'C9#0', 'C9#1', 'D9#0', 'D9#1']
    const html = await render({ cards, brightCards: ['D9#1'] })
    expect((html.match(/data-hand-card/g) || []).length).toBe(5)
    expect(html).toContain('data-card-id="D9#1"')
    expect(html).toContain('亮')
    expect(html).not.toContain('data-card-id="C9#0"')
  })

  it('不可用牌用不透明遮罩变暗，不降整卡 opacity（叠放不透出下层）', async () => {
    const html = await render({
      cards: ['S9#0', 'H9#0'],
      playable: ['S9#0']
    })
    expect(html).not.toContain('opacity-45')
    expect(html).toContain('hand-card-dim')
  })

  it('展开态渲染整列全部实例，且每张牌可独立选中', async () => {
    const cards = ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'C9#0', 'C9#1', 'D9#0', 'D9#1']
    const [column] = buildHandColumns(cards, 'rank', null)
    const html = await render({ cards, selected: ['S9#1'], defaultExpanded: [column.key] })
    expect((html.match(/data-hand-card/g) || []).length).toBe(8)
    expect(html).toContain('×8')
    expect(html).toContain('aria-expanded="true"')
    expect(html).toContain('aria-label="黑桃9 共 8 张，点击折叠"')
    let cursor = 0
    for (const id of cards) {
      const index = html.indexOf(`data-card-id="${id}"`, cursor)
      expect(index, `应渲染牌实例 ${id}`).toBeGreaterThanOrEqual(0)
      cursor = index + 1
    }
    expect(buttonTag(html, 'S9#1')).toContain('aria-pressed="true"')
    expect(buttonTag(html, 'S9#0')).toContain('aria-pressed="false"')
  })
})

describe('HandCards 排序档位（改正 #8）', () => {
  it('点数档按点数降序', async () => {
    const html = await render({ cards: ['S5#0', 'S9#0', 'S3#0'], sortMode: 'rank' })
    expect(cardLabels(html)).toEqual(['黑桃9', '黑桃5', '黑桃3'])
  })

  it('花色档按 ♠♥♣♦ 升序，同花色点数降序', async () => {
    const html = await render({ cards: ['H9#0', 'S3#0', 'S9#0'], sortMode: 'suit' })
    expect(cardLabels(html)).toEqual(['黑桃9', '黑桃3', '红桃9'])
  })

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

  it('主牌档下主牌在前、非主牌在后（主花色靠左）', async () => {
    const html = await render({
      cards: ['H3#0', 'S3#0', 'JOKER_BIG#0'],
      trump: TRUMP,
      sortMode: 'trump'
    })
    const labels = cardLabels(html)
    expect(labels[0]).toBe('黑桃3')
    expect(labels[labels.length - 1]).toBe('红桃3')
  })
})
