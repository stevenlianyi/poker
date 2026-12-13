/** 房间、邀请码与大厅列表（04 §6） */

import { api } from './http'
import type { RoomInfo, RoomJoin } from '../types'

export function listRooms(groupCode: string, limit = 20): Promise<{ rooms: RoomInfo[] }> {
  const query = new URLSearchParams({ group_code: groupCode, limit: String(limit) })
  return api.get<{ rooms: RoomInfo[] }>(`/rooms?${query.toString()}`)
}

export function createRoom(payload: {
  group_code: string
  room_name: string
  template_id: number
  guest_allow?: boolean
  spectate_allow?: boolean
  decks?: number
}): Promise<{ room: RoomInfo }> {
  return api.post<{ room: RoomInfo }>('/rooms', payload)
}

/** 公开端点：邀请码即凭证（04 §6 #28） */
export function roomByCode(roomCode: string): Promise<{ room: RoomInfo; join: RoomJoin }> {
  return api.get<{ room: RoomInfo; join: RoomJoin }>(`/rooms/code/${roomCode}`)
}

export function closeRoom(roomId: number, reason = ''): Promise<{ ok: boolean }> {
  return api.post<{ ok: boolean }>(`/rooms/${roomId}/close`, { reason })
}
