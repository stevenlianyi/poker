/**
 * 手牌排序与主牌判定（05 §4.5.4、07 §1.2；改正 #6、#8）。
 *
 * 只测纯函数：主牌口径与后端 `trump.TrumpContext.isTrump()` 同源，
 * 排序只影响展示，不改牌 ID，也不推断牌型合法性。
 */
import { describe, expect, it } from 'vitest'

import type { TrumpView } from '../../types'
import { compareHandKeys, isTrumpKey, suitOrderOf, trumpTierOf } from '../cards'

function trumpOf(level: number, suit: string | null, noTrump = false): TrumpView {
  return {
    mode: noTrump ? 'noTrump' : 'suit',
    no_trump: noTrump,
    level,
    level_label: String(level),
    suit,
    suit_name: '',
    suit_glyph: '',
    level_as_trump: false,
    trump_count: 18
  }
}

function sorted(
  keys: string[],
  mode: 'rank' | 'suit' | 'trump',
  view?: TrumpView | null,
  levelRank?: number | null
): string[] {
  return [...keys].sort((left, right) => compareHandKeys(left, right, mode, view, levelRank))
}

describe('isTrumpKey（07 §1.2 主牌口径）', () => {
  it('有主局：王 + 主花色 + 级牌都是主，副花色不是', () => {
    const view = trumpOf(7, 'S')
    expect(isTrumpKey('JOKER_BIG', view)).toBe(true)
    expect(isTrumpKey('JOKER_SMALL', view)).toBe(true)
    expect(isTrumpKey('S3', view)).toBe(true)
    expect(isTrumpKey('S7', view)).toBe(true)
    expect(isTrumpKey('H7', view)).toBe(true)
    expect(isTrumpKey('H3', view)).toBe(false)
    expect(isTrumpKey('D7', view)).toBe(true)
    // 牌实例 ID 与裸键同判
    expect(isTrumpKey('S7#1', view)).toBe(true)
  })

  it('级牌 2：级别号 2 对应 rank 15，别漏判', () => {
    const view = trumpOf(2, 'S')
    expect(isTrumpKey('H2', view)).toBe(true)
    expect(isTrumpKey('S2', view)).toBe(true)
    expect(isTrumpKey('H3', view)).toBe(false)
  })

  it('无主局：王 + 四色级牌都是主，副牌不是', () => {
    const view = trumpOf(7, null, true)
    expect(isTrumpKey('JOKER_BIG', view)).toBe(true)
    expect(isTrumpKey('S7', view)).toBe(true)
    expect(isTrumpKey('H7', view)).toBe(true)
    expect(isTrumpKey('S3', view)).toBe(false)
    // 打 2 无主：四色 2 都是主牌
    const levelTwo = trumpOf(2, null, true)
    for (const key of ['S2', 'H2', 'C2', 'D2']) {
      expect(isTrumpKey(key, levelTwo)).toBe(true)
    }
    expect(isTrumpKey('SA', levelTwo)).toBe(false)
  })

  it('没有 trump 段（拱猪/掼蛋）一律不是主牌', () => {
    expect(isTrumpKey('S3', null)).toBe(false)
    expect(isTrumpKey('JOKER_BIG', undefined)).toBe(false)
  })
})

describe('trumpTierOf（主花色靠左）', () => {
  it('主花色 0、级牌 1、王 2，非主牌 -1', () => {
    const view = trumpOf(7, 'S')
    expect(trumpTierOf('SA', view)).toBe(0)
    expect(trumpTierOf('S7', view)).toBe(0)
    expect(trumpTierOf('H7', view)).toBe(1)
    expect(trumpTierOf('JOKER_BIG', view)).toBe(2)
    expect(trumpTierOf('H3', view)).toBe(-1)
  })
})

describe('compareHandKeys（三档排序）', () => {
  it('点数档：按牌点大小降序，2 是小牌、同点按 ♠♥♣♦', () => {
    expect(sorted(['D3', 'SA', 'S2', 'H2', 'C4'], 'rank')).toEqual(['SA', 'C4', 'D3', 'S2', 'H2'])
    expect(suitOrderOf('S')).toBeLessThan(suitOrderOf('D'))
  })

  it('点数档：掼蛋打 4 时级牌 4 最大、2 最小（wild.rank=4）', () => {
    expect(
      sorted(['S2', 'H2', 'SA', 'S3', 'C4', 'H4', 'D4', 'JOKER_BIG', 'JOKER_SMALL'], 'rank', null, 4)
    ).toEqual(['JOKER_BIG', 'JOKER_SMALL', 'H4', 'C4', 'D4', 'SA', 'S3', 'S2', 'H2'])
  })

  it('点数档：掼蛋打 2 时四色 2 都是级牌（wild.rank=15）', () => {
    expect(sorted(['SA', 'S2', 'H2', 'JOKER_SMALL'], 'rank', null, 15)).toEqual([
      'JOKER_SMALL',
      'S2',
      'H2',
      'SA'
    ])
  })

  it('点数档：升级(双扣)按主牌序排序（打 7 主 ♠，副牌 2 最小）', () => {
    const view = trumpOf(7, 'S')
    expect(
      sorted(['H2', 'S2', 'D3', 'S3', 'SA', 'S7', 'H7', 'D7', 'S9', 'JOKER_BIG'], 'rank', view)
    ).toEqual([
      'JOKER_BIG',
      'S7',
      'H7',
      'D7',
      'SA',
      'S9',
      'S3',
      'S2',
      'D3',
      'H2'
    ])
  })

  it('点数档：升级无主打 7 时四色 7 同档最前，2 最小', () => {
    const view = trumpOf(7, null, true)
    expect(sorted(['S7', 'H7', 'SA', 'HQ', 'D3', 'H2', 'JOKER_BIG'], 'rank', view)).toEqual([
      'JOKER_BIG',
      'S7',
      'H7',
      'SA',
      'HQ',
      'D3',
      'H2'
    ])
  })

  it('花色档：花色升序，同花色点数降序', () => {
    expect(sorted(['D2', 'S3', 'SA', 'H5'], 'suit')).toEqual(['SA', 'S3', 'H5', 'D2'])
  })

  it('花色档：同花色内也按牌点大小（掼蛋打 2：2 是级牌，排在 A 前）', () => {
    expect(sorted(['SA', 'S2', 'S3', 'H2'], 'suit', null, 15)).toEqual(['S2', 'SA', 'S3', 'H2'])
  })

  it('主牌档：主牌整体在前，主花色在组内最靠左', () => {
    const view = trumpOf(7, 'S')
    const order = sorted(['H3', 'S3', 'H7', 'JOKER_BIG', 'D3', 'SA', 'JOKER_SMALL'], 'trump', view)
    // 主牌：主花色（S3, SA）→ 副级牌（H7）→ 王（大王、小王）；非主牌随后按花色升序
    expect(order).toEqual(['SA', 'S3', 'H7', 'JOKER_BIG', 'JOKER_SMALL', 'H3', 'D3'])
    // 主牌全部落在非主牌之前
    const firstPlain = order.findIndex((key) => !isTrumpKey(key, view))
    expect(order.slice(0, firstPlain).every((key) => isTrumpKey(key, view))).toBe(true)
  })

  it('主牌档：同档同点数按 ♠♥♣♦ 排，副花色级牌不再按牌键乱序', () => {
    const view = trumpOf(7, 'S')
    expect(sorted(['D7', 'C7', 'H7'], 'trump', view)).toEqual(['H7', 'C7', 'D7'])
  })

  it('主牌档：主花色级牌排在主花色 A 之前（按牌力序）', () => {
    const view = trumpOf(7, 'S')
    expect(sorted(['S7', 'SA', 'S3'], 'trump', view)).toEqual(['S7', 'SA', 'S3'])
  })

  it('主牌档：无 trump 段时等价点数档（拱猪/掼蛋不显示该 chip）', () => {
    const keys = ['D3', 'SA', 'S2', 'H2']
    expect(sorted(keys, 'trump', null)).toEqual(sorted(keys, 'rank'))
  })

  it('主牌档：打 2 无主时四色 2 归拢在最前，不再散落在各花色里', () => {
    const view = trumpOf(2, null, true)
    const keys = ['SA', 'D3', 'H2', 'S2', 'HK', 'C2', 'D2', 'JOKER_SMALL']
    expect(sorted(keys, 'trump', view)).toEqual([
      'S2',
      'H2',
      'C2',
      'D2',
      'JOKER_SMALL',
      'SA',
      'HK',
      'D3'
    ])
  })
})
