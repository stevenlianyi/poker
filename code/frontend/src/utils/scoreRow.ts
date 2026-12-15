/**
 * 拱猪收获行 / 他家分牌行的横向排布（05 §4.5.5，U4）。
 *
 * 默认并排完整牌面；行宽不足时改为横向叠放（后一张压前一张右侧，逐张至少露出
 * 左上角牌名）。切换只由容器实测宽度与牌宽决定，不使用固定张数阈值。
 * `forceOverlap=true` 时始终叠放且步距取 minStep，只露牌角以压缩整行宽度。
 */
export interface ScoreRowLayout {
  /** 是否切换为横向叠放 */
  overlap: boolean
  /** 相邻牌的横向步距（px）：并排时 = 牌宽，叠放时 < 牌宽 */
  step: number
  /** 整行实际占用宽度（px） */
  width: number
}

export const SCORE_ROW_GAP = 2

export function layoutScoreRow(
  containerWidth: number,
  cardWidth: number,
  count: number,
  gap = SCORE_ROW_GAP,
  /** 最小步距覆盖（手机 compact 分组更窄时用；仍不得小于露出左上角牌名） */
  minStepOverride?: number,
  /** 始终叠放：步距直接取 minStep，只露牌角，不再随容器宽度铺开 */
  forceOverlap = false
): ScoreRowLayout {
  if (count <= 0 || cardWidth <= 0) return { overlap: false, step: cardWidth, width: 0 }
  if (count === 1) return { overlap: false, step: cardWidth, width: cardWidth }

  // 左上角牌名至少保留牌宽的 40%（40px → 16px、34px → 14px），且不小于 12px
  const minStep =
    minStepOverride && minStepOverride > 0
      ? Math.max(8, Math.round(minStepOverride))
      : Math.max(12, Math.round(cardWidth * 0.4))
  if (forceOverlap) {
    return { overlap: true, step: minStep, width: cardWidth + (count - 1) * minStep }
  }

  const natural = count * cardWidth + (count - 1) * gap
  if (containerWidth <= 0 || natural <= containerWidth) {
    return { overlap: false, step: cardWidth, width: natural }
  }
  const step = Math.max(minStep, Math.min(cardWidth, (containerWidth - cardWidth) / (count - 1)))
  return { overlap: true, step, width: cardWidth + (count - 1) * step }
}
