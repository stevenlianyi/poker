/** 好友群与偏好（04 §3、§4） */

import { api } from './http'
import type { GroupInfo, UserPrefs } from '../types'

export function listGroups(): Promise<{ groups: GroupInfo[] }> {
  return api.get<{ groups: GroupInfo[] }>('/groups')
}

export function createGroup(payload: {
  group_name: string
  group_code?: string
}): Promise<{ group: GroupInfo }> {
  return api.post<{ group: GroupInfo }>('/groups', payload)
}

export function getPrefs(): Promise<{ prefs: UserPrefs }> {
  return api.get<{ prefs: UserPrefs }>('/prefs')
}

export function updatePrefs(payload: { last_group_id?: number }): Promise<{ prefs: UserPrefs }> {
  return api.patch<{ prefs: UserPrefs }>('/prefs', payload)
}
