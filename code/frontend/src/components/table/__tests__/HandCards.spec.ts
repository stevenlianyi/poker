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
import {
  buildHandColumns,
  buildOrganizedHandColumns,
  pickVisibleColumnIds
} from '../../../utils/handColumns'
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

  it('主牌档：主花色级牌与副花色级牌按档位分开，副花色级牌按花色各成一列', () => {
    const columns = buildHandColumns(
      ['S7#0', 'H7#0', 'C7#0', 'D7#0', 'H3#0'],
      'trump',
      TRUMP
    )
    expect(columns.find((column) => column.ids.includes('S7#0'))?.ids).toEqual(['S7#0'])
    expect(columns.find((column) => column.ids.includes('H7#0'))?.ids).toEqual(['H7#0'])
    expect(columns.find((column) => column.ids.includes('C7#0'))?.ids).toEqual(['C7#0'])
    expect(columns.find((column) => column.ids.includes('D7#0'))?.ids).toEqual(['D7#0'])
    expect(columns.find((column) => column.ids.includes('H3#0'))?.ids).toEqual(['H3#0'])
  })

  it('主牌档：副花色级牌黑桃2与梅花2不竖排', () => {
    // 主花色方片、级牌 2：♠2/♣2 同为 tier1 级牌，修复前共用 T|1|15 被叠成一列
    const view: TrumpView = {
      ...TRUMP,
      suit: 'D',
      suit_name: '方片',
      suit_glyph: '♦',
      level: 2,
      level_label: '2'
    }
    const columns = buildHandColumns(['C2#0', 'S2#0'], 'trump', view)
    expect(columns).toHaveLength(2)
    expect(columns.find((column) => column.ids.includes('S2#0'))?.ids).toEqual(['S2#0'])
    expect(columns.find((column) => column.ids.includes('C2#0'))?.ids).toEqual(['C2#0'])
  })

  it('主牌档：同花色级牌副本仍合为一列', () => {
    const columns = buildHandColumns(['C7#0', 'C7#1'], 'trump', TRUMP)
    expect(columns).toHaveLength(1)
    expect(columns[0].ids).toEqual(['C7#0', 'C7#1'])
  })

  it('主牌档：副牌按花色分列，不同花色的同点数不竖排', () => {
    // 主花色 S、级牌 7：♣K 与 ♦K 都是副牌且排序后相邻；修复前共用 N|K 被叠成一列
    const columns = buildHandColumns(['DK#0', 'CK#0', 'D9#0', 'C9#0'], 'trump', TRUMP)
    expect(columns).toHaveLength(4)
    expect(columns.find((column) => column.ids.includes('CK#0'))?.ids).toEqual(['CK#0'])
    expect(columns.find((column) => column.ids.includes('DK#0'))?.ids).toEqual(['DK#0'])
    expect(columns.find((column) => column.ids.includes('C9#0'))?.ids).toEqual(['C9#0'])
    expect(columns.find((column) => column.ids.includes('D9#0'))?.ids).toEqual(['D9#0'])
  })

  it('主牌档：同花色同点数的副本仍合为一列（对子叠放不变）', () => {
    const columns = buildHandColumns(['CK#0', 'CK#1'], 'trump', TRUMP)
    expect(columns).toHaveLength(1)
    expect(columns[0].ids).toEqual(['CK#0', 'CK#1'])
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

  it('掼蛋打 2：服务端 wild.rank=15 时红桃 2 显示「配」角标，黑桃 2 不显示', async () => {
    const html = await render({
      cards: ['S2#1', 'H2#0', 'C7#0'],
      wild: { suit: 'H', rank: 15, label: '♥2', desc: '逢人配（红桃级牌）' }
    })
    const sStart = html.indexOf('data-card-id="S2#1"')
    const hStart = html.indexOf('data-card-id="H2#0"')
    const cStart = html.indexOf('data-card-id="C7#0"')
    expect(html.slice(sStart, hStart)).not.toContain('逢人配')
    expect(html.slice(hStart, cStart)).toContain('逢人配')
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

describe('整理牌列模型（改正 #16，05 v0.5 §4.5.4）', () => {
  it('整理态把整条顺子压进同一竖列，列顺序仍按当前排序', () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', 'H9#0', 'C9#0']
    const columns = buildOrganizedHandColumns(cards, 'rank', null, true)
    expect(columns.map((column) => column.kind)).toEqual(['normal', 'straight'])
    expect(columns[0].ids).toEqual(['H9#0', 'C9#0'])
    expect(columns[1].ids).toEqual(['S7#0', 'D6#0', 'C5#0', 'H4#0', 'S3#0'])
  })

  it('拖拉机/连对不竖排：三对连续仍按同点数三列显示（掼蛋）', () => {
    const cards = ['S8#0', 'H8#0', 'S9#0', 'H9#0', 'S10#0', 'H10#0']
    const columns = buildOrganizedHandColumns(cards, 'rank', null, true)
    expect(columns).toHaveLength(3)
    expect(columns.every((column) => column.kind === 'normal')).toBe(true)
    expect(columns.map((column) => column.ids.length)).toEqual([2, 2, 2])
    expect(columns.map((column) => column.ids)).toEqual(
      buildHandColumns(cards, 'rank', null).map((column) => column.ids)
    )
  })

  it('没有顺子牌型的族（升级/拱猪）整理态不制造顺子竖列', () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0']
    const columns = buildOrganizedHandColumns(cards, 'rank', null, false)
    expect(columns).toHaveLength(5)
    expect(columns.every((column) => column.kind === 'normal')).toBe(true)
    expect(columns.map((column) => column.ids)).toEqual(
      buildHandColumns(cards, 'rank', null).map((column) => column.ids)
    )
  })

  it('没有顺子时整理态等同普通同点数竖列', () => {
    const cards = ['S9#0', 'H5#0', 'C3#0']
    expect(buildOrganizedHandColumns(cards, 'rank', null, true)).toEqual(
      buildHandColumns(cards, 'rank', null)
    )
  })

  it('花色档下顺子竖列的位置与列内顺序仍服从当前排序', () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', 'H9#0']
    const columns = buildOrganizedHandColumns(cards, 'suit', null, true)
    expect(columns.map((column) => column.kind)).toEqual(['straight', 'normal'])
    expect(columns[0].ids).toEqual(['S7#0', 'S3#0', 'H4#0', 'C5#0', 'D6#0'])
    expect(columns[1].ids).toEqual(['H9#0'])
  })

  it('顺子每个点数只取一张，余下同点数副本仍留普通竖列', () => {
    const cards = ['S5#0', 'S5#1', 'H5#0', 'S6#0', 'S7#0', 'S8#0', 'S9#0']
    const columns = buildOrganizedHandColumns(cards, 'rank', null, true)
    expect(columns.map((column) => column.kind)).toEqual(['straight', 'normal'])
    expect(columns[0].ids).toEqual(['S9#0', 'S8#0', 'S7#0', 'S6#0', 'S5#0'])
    expect(columns[1].ids).toEqual(['S5#1', 'H5#0'])
  })

  it('A 可作最小（A2345）成一条顺子', () => {
    const cards = ['SA#0', 'S2#0', 'S3#0', 'S4#0', 'S5#0']
    const columns = buildOrganizedHandColumns(cards, 'rank', null, true)
    expect(columns).toHaveLength(1)
    expect(columns[0].kind).toBe('straight')
    expect(columns[0].ids).toHaveLength(5)
  })
})

describe('HandCards 整理态渲染（改正 #16）', () => {
  it('掼蛋整理态出现顺子列，非整理态仍按同点数分列', async () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0']
    const organized = await render({
      cards,
      straightOrganize: true,
      organized: true
    })
    expect((organized.match(/data-column-kind="straight"/g) || []).length).toBe(1)
    expect((organized.match(/data-column-kind="normal"/g) || []).length).toBe(0)
    const normal = await render({ cards, straightOrganize: true, organized: false })
    expect(normal).not.toContain('data-column-kind="straight"')
    expect((normal.match(/data-column-kind="normal"/g) || []).length).toBe(5)
  })

  it('升级/拱猪整理态不制造顺子列（只收起/重排）', async () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0']
    const html = await render({
      cards,
      straightOrganize: false,
      organized: true
    })
    expect(html).not.toContain('data-column-kind="straight"')
    expect((html.match(/data-column-kind="normal"/g) || []).length).toBe(5)
  })

  it('连续 7 点只压出恰好 5 张顺子，余下点回普通列', async () => {
    const html = await render({
      cards: ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', 'H8#0', 'C9#0'],
      straightOrganize: true,
      organized: true
    })
    expect((html.match(/data-column-kind="straight"/g) || []).length).toBe(1)
    expect((html.match(/data-column-kind="normal"/g) || []).length).toBe(2)
    // 顺子列 5 张 + 8、9 各 1 张
    expect((html.match(/data-hand-card/g) || []).length).toBe(7)
    expect(html).not.toContain('×7')
  })
})
