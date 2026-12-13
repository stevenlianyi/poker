/**
 * 战绩、统计、排行与回放（04 §7）。
 *
 * 全部只读：这里只有 GET，前端不计算任何胜负或分数，字段缺省一律降级成「—」。
 * 统计条（大厅 S7 起使用）失败时返回 null，由页面显示占位而不是报错。
 */

import { api } from './http'
import type {
  HistoryGame,
  HistoryGameDetail,
  HistoryRanking,
  HistoryStats,
  ReplayPayload
} from '../types'

export interface GameListResult {
  games: HistoryGame[]
  scope: string
}

export interface GameListQuery {
  groupCode?: string
  /** `mine`（默认，跨群含客队场次）/ `group`（本群，仅成员） */
  scope?: 'mine' | 'group'
  limit?: number
  beforeID?: number
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === '' || value === null) continue
    search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export async function stats(groupCode: string): Promise<HistoryStats | null> {
  try {
    const result = await api.get<{ stats: HistoryStats }>(
      `/history/stats${query({ group_code: groupCode })}`
    )
    // S12 起 stats 字段直接铺在响应体上（不是包一层 stats），两种形态都兼容
    return (result.stats ?? (result as unknown as HistoryStats)) || null
  } catch {
    return null
  }
}

export async function myStats(groupCode: string): Promise<HistoryStats> {
  const result = await api.get<HistoryStats>(`/history/stats${query({ group_code: groupCode })}`)
  return result
}

export async function listGames(options: GameListQuery = {}): Promise<GameListResult> {
  const result = await api.get<GameListResult>(
    `/history/games${query({
      group_code: options.groupCode,
      scope: options.scope ?? 'mine',
      limit: options.limit,
      before_id: options.beforeID
    })}`
  )
  return { games: result.games ?? [], scope: result.scope ?? 'mine' }
}

export async function gameDetail(gameID: number): Promise<HistoryGameDetail> {
  return api.get<HistoryGameDetail>(`/history/games/${gameID}`)
}

export async function roundEvents(
  gameID: number,
  roundNo: number,
  fromSeq = 0
): Promise<ReplayPayload> {
  return api.get<ReplayPayload>(
    `/history/games/${gameID}/rounds/${roundNo}/events${query({ from_seq: fromSeq })}`
  )
}

export async function ranking(groupCode: string, limit = 30): Promise<HistoryRanking> {
  return api.get<HistoryRanking>(`/history/ranking${query({ group_code: groupCode, limit })}`)
}
