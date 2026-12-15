// @vitest-environment jsdom
/**
 * U6 无群加载（05 §3，改正 #19）：群列表为空是正常状态，不抛错、不重复拉取、不产生无效当前群。
 */
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useGroupStore } from '../group'

const api = vi.hoisted(() => ({
  listGroups: vi.fn(),
  getPrefs: vi.fn()
}))

vi.mock('../../api/groups', () => ({
  listGroups: api.listGroups,
  getPrefs: api.getPrefs,
  createGroup: vi.fn(),
  updateGroup: vi.fn(),
  listMembers: vi.fn(),
  addMember: vi.fn(),
  updateMember: vi.fn(),
  removeMember: vi.fn(),
  transferOwner: vi.fn(),
  updatePrefs: vi.fn()
}))
vi.mock('../../audio/soundPrefs', () => ({ applyServerPrefs: vi.fn() }))

const PREF = {
  last_group_id: null,
  skin_code: '',
  sound_enabled: true,
  sound_volume: 0.7,
  chat_sound: true,
  card_sort_mode: 'rank'
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('group.loadGroups 空列表', () => {
  it('不报错、不重复拉取、无当前群', async () => {
    api.listGroups.mockResolvedValue({ groups: [] })
    api.getPrefs.mockResolvedValue({ prefs: PREF })

    const store = useGroupStore()
    await store.loadGroups()
    await store.loadGroups()

    expect(api.listGroups).toHaveBeenCalledTimes(1)
    expect(store.loaded).toBe(true)
    expect(store.loading).toBe(false)
    expect(store.hasGroups).toBe(false)
    expect(store.currentGroup).toBeNull()
    expect(store.currentGroupCode).toBe('')
    expect(store.canManage).toBe(false)
  })
})
