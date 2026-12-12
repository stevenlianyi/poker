/**
 * 战绩统计（04 §7 #36）。
 *
 * S12 才会落地 `processor/historyService.py`；S7 的大厅统计条先按同一路径取数，
 * 404 / 503 一律降级成「—」——不本地推算任何场次或胜负。
 */

import { api } from './http'
import type { HistoryStats } from '../types'

export async function stats(groupCode: string): Promise<HistoryStats | null> {
  try {
    const query = new URLSearchParams({ group_code: groupCode })
    const result = await api.get<{ stats: HistoryStats }>(`/history/stats?${query.toString()}`)
    return result.stats ?? null
  } catch {
    return null
  }
}
