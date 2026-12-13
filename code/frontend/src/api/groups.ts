/** 好友群与偏好（04 §3、§4） */

import { api } from './http'
import type { GroupInfo, GroupMember, UserPrefs } from '../types'

export function listGroups(): Promise<{ groups: GroupInfo[] }> {
  return api.get<{ groups: GroupInfo[] }>('/groups')
}

export function createGroup(payload: {
  group_name: string
  group_code?: string
}): Promise<{ group: GroupInfo }> {
  return api.post<{ group: GroupInfo }>('/groups', payload)
}

/** PATCH 只发显式字段；服务端不支持用空串清空默认玩法族/皮肤 */
export function updateGroup(
  groupCode: string,
  payload: {
    group_name?: string
    default_rule_family_code?: string
    default_skin_code?: string
  }
): Promise<{ group: GroupInfo }> {
  return api.patch<{ group: GroupInfo }>(
    `/groups/${encodeURIComponent(groupCode)}`,
    payload
  )
}

export function listMembers(groupCode: string): Promise<{ members: GroupMember[] }> {
  return api.get<{ members: GroupMember[] }>(
    `/groups/${encodeURIComponent(groupCode)}/members`
  )
}

export function addMember(
  groupCode: string,
  payload: { login_id: string; member_role: 'ADMIN' | 'MEMBER' }
): Promise<{ member: GroupMember }> {
  return api.post<{ member: GroupMember }>(
    `/groups/${encodeURIComponent(groupCode)}/members`,
    payload
  )
}

export function updateMember(
  groupCode: string,
  loginId: string,
  payload: {
    member_role?: 'ADMIN' | 'MEMBER'
    member_status?: 'ACTIVE' | 'DISABLED'
    nick_name?: string
  }
): Promise<{ member: GroupMember }> {
  return api.patch<{ member: GroupMember }>(
    `/groups/${encodeURIComponent(groupCode)}/members/${encodeURIComponent(loginId)}`,
    payload
  )
}

export function removeMember(groupCode: string, loginId: string): Promise<{ ok: boolean }> {
  return api.del<{ ok: boolean }>(
    `/groups/${encodeURIComponent(groupCode)}/members/${encodeURIComponent(loginId)}`
  )
}

export function transferOwner(groupCode: string, loginId: string): Promise<{ group: GroupInfo }> {
  return api.post<{ group: GroupInfo }>(
    `/groups/${encodeURIComponent(groupCode)}/transfer-owner`,
    { login_id: loginId }
  )
}

export function getPrefs(): Promise<{ prefs: UserPrefs }> {
  return api.get<{ prefs: UserPrefs }>('/prefs')
}

/** PATCH 只发显式字段；08 §5 音效偏好与 last_group_id 共用同一端点（04 §4） */
export function updatePrefs(payload: {
  last_group_id?: number
  sound_enabled?: boolean
  sound_volume?: number
  chat_sound?: boolean
}): Promise<{ prefs: UserPrefs }> {
  return api.patch<{ prefs: UserPrefs }>('/prefs', payload)
}
