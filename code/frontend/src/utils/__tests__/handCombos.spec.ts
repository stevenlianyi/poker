import { describe, expect, it } from 'vitest'

import type { TrumpView, WildView } from '../../types'
import { cardInfo } from '../cards'
import { buildComboVariants, buildOrganizeCandidates } from '../handCombos'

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

describe('buildOrganizeCandidates · 掼蛋（05 v0.9 §4.5.4）', () => {
  it('连续 3-9 逐窗口列出顺子候选', () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', 'H8#0', 'C9#0']
    const candidates = buildOrganizeCandidates(cards, 'guandan', null, null)
    expect(candidates.map((item) => item.kind)).toEqual(['straight', 'straight', 'straight'])
    expect(candidates.map((item) => item.label)).toEqual([
      '顺子 3-7',
      '顺子 4-8',
      '顺子 5-9'
    ])
    expect(candidates[0].key).toBe('straight|3')
  })

  it('A 可作最小；整条同花色只生成同花顺、不混入顺子', () => {
    const cards = ['SA#0', 'S2#0', 'S3#0', 'S4#0', 'S5#0']
    const candidates = buildOrganizeCandidates(cards, 'guandan', null, null)
    expect(candidates.some((item) => item.kind === 'straight')).toBe(false)
    const flush = candidates.find((item) => item.kind === 'straight_flush')
    expect(flush?.label).toBe('同花顺 ♠A-5')
    expect(flush?.ids).toHaveLength(5)
  })

  it('顺子与同花顺各自独立；顺子变体不含整条同花色', () => {
    const cards = ['S3#0', 'S4#0', 'S5#0', 'S6#0', 'S7#0', 'H3#0']
    const candidates = buildOrganizeCandidates(cards, 'guandan', null, null)
    const straight = candidates.find((item) => item.kind === 'straight')
    const flush = candidates.find((item) => item.kind === 'straight_flush')
    expect(straight?.label).toBe('顺子 3-7')
    expect(flush?.label).toBe('同花顺 ♠3-7')
    expect(straight).toBeTruthy()
    const variants = buildComboVariants(straight!, cards, null)
    expect(variants.length).toBeGreaterThan(0)
    for (const ids of variants) {
      const suits = new Set(ids.map((id) => cardInfo(id).suit))
      expect(suits.size).toBeGreaterThan(1)
    }
  })

  it('连对恰好 3 对、钢板恰好 2 组三张的连续窗口', () => {
    const pairs = [
      'S3#0',
      'H3#0',
      'S4#0',
      'H4#0',
      'S5#0',
      'H5#0',
      'S6#0',
      'H6#0'
    ]
    const pairCandidates = buildOrganizeCandidates(pairs, 'guandan', null, null)
    expect(
      pairCandidates
        .filter((item) => item.kind === 'consecutive_pairs')
        .map((item) => item.label)
    ).toEqual(['连对 3-5', '连对 4-6'])

    const triples = [
      'S3#0',
      'H3#0',
      'C3#0',
      'S4#0',
      'H4#0',
      'C4#0',
      'S5#0',
      'H5#0',
      'C5#0'
    ]
    const plateCandidates = buildOrganizeCandidates(triples, 'guandan', null, null)
    expect(
      plateCandidates
        .filter((item) => item.kind === 'steel_plate')
        .map((item) => item.label)
    ).toEqual(['钢板 3-4', '钢板 4-5'])
  })

  it('三带二/四带二每个核心只给一个代表配牌；三带一已取消', () => {
    const cards = ['S7#0', 'H7#0', 'C7#0', 'S5#0', 'H5#0', 'S3#0']
    const candidates = buildOrganizeCandidates(cards, 'guandan', null, null)
    expect(candidates.map((item) => String(item.kind))).not.toContain('triple_with_one')
    expect(candidates.some((item) => item.label.startsWith('三带一'))).toBe(false)
    expect(candidates.find((item) => item.kind === 'triple_with_pair')?.label).toBe(
      '三带二 7带5'
    )
    expect(candidates.find((item) => item.kind === 'four_with_two')).toBeUndefined()

    const fourCards = ['S8#0', 'S8#1', 'H8#0', 'H8#1', 'S3#0', 'H4#0']
    const fourCandidates = buildOrganizeCandidates(fourCards, 'guandan', null, null)
    expect(fourCandidates.find((item) => item.kind === 'four_with_two')?.label).toBe(
      '四带二 8带3,4'
    )
  })

  it('炸弹只保留最大组；逢人配不补位、不参与候选', () => {
    const cards = ['S7#0', 'S7#1', 'H7#0', 'H7#1', 'C7#0', 'C7#1']
    const candidates = buildOrganizeCandidates(cards, 'guandan', null, null)
    const bombs = candidates.filter((item) => item.kind === 'bomb')
    expect(bombs).toHaveLength(1)
    expect(bombs[0].label).toBe('炸弹 6×7')
    expect(bombs[0].ids).toHaveLength(6)
    expect(bombs[0].variable).toBe(true)

    const wild: WildView = { suit: 'H', rank: 15, label: '♥2', desc: '逢人配' }
    const withWild = ['S2#0', 'S2#1', 'C2#0', 'C2#1', 'H2#0', 'H2#1']
    const wildCandidates = buildOrganizeCandidates(withWild, 'guandan', null, wild)
    const bomb = wildCandidates.find((item) => item.kind === 'bomb')
    expect(bomb?.label).toBe('炸弹 4×2')
    expect(bomb?.ids).toEqual(['S2#0', 'S2#1', 'C2#0', 'C2#1'])
    expect(wildCandidates.every((item) => item.ids.every((id) => !id.startsWith('H2')))).toBe(
      true
    )
  })

  it('天王炸（2 小 2 大）', () => {
    const cards = ['JOKER_SMALL#0', 'JOKER_SMALL#1', 'JOKER_BIG#0', 'JOKER_BIG#1']
    const candidates = buildOrganizeCandidates(cards, 'guandan', null, null)
    expect(candidates.find((item) => item.kind === 'joker_bomb')?.label).toBe('天王炸')
  })

  it('固定张数同构变体：把代表牌放首位', () => {
    const cards = ['H3#0', 'D3#0', 'S4#0', 'H4#0', 'D5#0', 'H6#0', 'S7#0', 'D7#0']
    const candidate = buildOrganizeCandidates(cards, 'guandan', null, null).find(
      (item) => item.kind === 'straight'
    )!
    const variants = buildComboVariants(candidate, cards, null)
    expect(variants).toHaveLength(8)
    expect([...variants[0]].sort()).toEqual([...candidate.ids].sort())
  })
})

describe('buildOrganizeCandidates · 升级(双扣)与拱猪', () => {
  it('升级：拖拉机每条最大连续段一条，少选按对子组', () => {
    const cards = ['H3#0', 'H3#1', 'H4#0', 'H4#1', 'H5#0', 'H5#1']
    const candidates = buildOrganizeCandidates(cards, 'shuangkou', TRUMP, null)
    expect(candidates.map((item) => item.kind)).toEqual([
      'tractor',
      'pair',
      'pair',
      'pair'
    ])
    const tractor = candidates[0]
    expect(tractor.label).toBe('拖拉机 ♥3-5')
    expect(tractor.variable).toBe(true)
    expect(tractor.units).toHaveLength(3)
  })

  it('升级主牌序：小王对 + 主级牌对 + 副级牌对连成一条最大拖拉机', () => {
    const cards = [
      'JOKER_SMALL#0',
      'JOKER_SMALL#1',
      'S7#0',
      'S7#1',
      'H7#0',
      'H7#1'
    ]
    const candidates = buildOrganizeCandidates(cards, 'shuangkou', TRUMP, null)
    const tractor = candidates.find((item) => item.kind === 'tractor')
    expect(tractor?.label).toBe('拖拉机 主♥7-小王')
    expect(tractor?.ids).toHaveLength(6)
    expect(tractor?.units).toHaveLength(3)
  })

  it('升级对子按同花色同点数（含王对）', () => {
    const cards = ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'JOKER_BIG#0', 'JOKER_BIG#1']
    const candidates = buildOrganizeCandidates(cards, 'shuangkou', TRUMP, null)
    const labels = candidates.filter((item) => item.kind === 'pair').map((item) => item.label)
    expect(labels).toContain('对子 ♠9')
    expect(labels).toContain('对子 ♥9')
    expect(labels).toContain('对子 大王')
  })

  it('拱猪：同花色同点数对子，按花色顺序', () => {
    const cards = ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'C9#0']
    const candidates = buildOrganizeCandidates(cards, 'gongzhu', null, null)
    expect(candidates.map((item) => item.kind)).toEqual(['pair', 'pair'])
    expect(candidates.map((item) => item.label)).toEqual(['对子 ♠9', '对子 ♥9'])
  })
})
