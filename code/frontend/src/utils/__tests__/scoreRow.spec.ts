/**
 * U4：拱猪收获行横向叠放判定（05 §4.5.5）。
 *
 * 是否叠放只看容器实测宽度与牌宽，不看固定张数阈值；默认并排完整牌面，
 * 放不下时步距收窄（逐张仍露左上角牌名），占用宽度不超过容器。
 */
import { describe, expect, it } from 'vitest'

import { layoutScoreRow } from '../scoreRow'

describe('U4 layoutScoreRow：按实测宽度切换并排/横向叠放', () => {
  it('宽度足够时并排完整牌面（含 2px 间距）', () => {
    const layout = layoutScoreRow(300, 40, 6)
    expect(layout.overlap).toBe(false)
    expect(layout.step).toBe(40)
    expect(layout.width).toBe(6 * 40 + 5 * 2)
  })

  it('宽度不足时切为横向叠放，后一张压前一张，整行不超出容器', () => {
    const layout = layoutScoreRow(180, 40, 6)
    expect(layout.overlap).toBe(true)
    expect(layout.step).toBeLessThan(40)
    expect(layout.step).toBeGreaterThanOrEqual(16)
    expect(layout.width).toBe(40 + 5 * layout.step)
    expect(layout.width).toBeLessThanOrEqual(180)
  })

  it('同一宽度下张数越多越需要叠放，不是固定张数阈值', () => {
    expect(layoutScoreRow(180, 40, 4).overlap).toBe(false)
    expect(layoutScoreRow(180, 40, 5).overlap).toBe(true)
  })

  it('极窄容器仍保留左上角牌名最小步距（牌宽 40% 且不小于 12px）', () => {
    expect(layoutScoreRow(80, 40, 8).step).toBe(16)
    expect(layoutScoreRow(60, 34, 8).step).toBe(14)
    expect(layoutScoreRow(60, 20, 8).step).toBe(12)
  })

  it('单张与空集合保持完整牌面，不做叠放', () => {
    expect(layoutScoreRow(10, 40, 1)).toEqual({ overlap: false, step: 40, width: 40 })
    expect(layoutScoreRow(10, 40, 0)).toEqual({ overlap: false, step: 40, width: 0 })
  })

  it('手机 compact 可收紧最小步距，但不能小于 8px', () => {
    const compact = layoutScoreRow(100, 44, 5, 2, 14)
    expect(compact.overlap).toBe(true)
    expect(compact.step).toBe(14)
    expect(compact.width).toBe(44 + 4 * 14)
    expect(layoutScoreRow(60, 44, 5, 2, 4).step).toBe(8)
  })

  it('stacked：容器再宽也始终叠放，步距只取 minStep（只露牌角）', () => {
    const stacked = layoutScoreRow(1000, 40, 6, 2, 14, true)
    expect(stacked.overlap).toBe(true)
    expect(stacked.step).toBe(14)
    expect(stacked.width).toBe(40 + 5 * 14)
    expect(layoutScoreRow(1000, 40, 6, 2, 0, true).step).toBe(16)
  })
})
