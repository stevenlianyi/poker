// @vitest-environment jsdom
/**
 * U6 顶栏无群态（05 §3 / §4.3，改正 #19）：
 * - 无群时不崩溃、不显示不存在的群；群切换器显示「还没有好友群」；
 * - 「规则」等群内导航入口不显示；
 * - 有群时保持原群名与导航。
 */
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import { useAuthStore } from '../../stores/auth'
import { useGroupStore } from '../../stores/group'
import type { GroupInfo } from '../../types'
import AppHeader from '../AppHeader.vue'

const api = vi.hoisted(() => ({
  listGroups: vi.fn(),
  getPrefs: vi.fn(),
  listFamilies: vi.fn()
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
vi.mock('../../api/rules', () => ({
  listFamilies: api.listFamilies,
  listTemplates: vi.fn(),
  updateTemplate: vi.fn(),
  copyTemplate: vi.fn(),
  previewSnapshot: vi.fn()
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

const GROUP: GroupInfo = {
  rec_id: 7,
  group_code: 'friends',
  group_name: '牌友群',
  owner_login_id: 'me',
  default_rule_family_code: 'gongzhu',
  default_skin_code: 'cc0-classic',
  group_status: 'ACTIVE',
  member_count: 3,
  my_role: 'OWNER'
}

function makeRouter() {
  const Blank = defineComponent({ render: () => h('div') })
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'lobby', component: Blank },
      { path: '/groups', name: 'groups', component: Blank },
      { path: '/rules', name: 'rules', component: Blank },
      { path: '/history', name: 'history', component: Blank },
      { path: '/admin/skins', name: 'skins', component: Blank }
    ]
  })
}

async function mountHeader(groups: GroupInfo[]) {
  api.listGroups.mockResolvedValue({ groups })
  api.getPrefs.mockResolvedValue({ prefs: PREF })
  api.listFamilies.mockResolvedValue({ families: [] })

  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.applyUser({
    login_id: 'newbie',
    nick_name: '新用户',
    avatar_id: '',
    role_name: '普通用户',
    role: 'member',
    active_flag: '1'
  })
  useGroupStore().reset()

  const router = makeRouter()
  await router.push('/')
  await router.isReady()

  const wrapper = mount(AppHeader, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('AppHeader 无群态', () => {
  it('显示「还没有好友群」且不出现群内规则入口', async () => {
    const wrapper = await mountHeader([])
    const text = wrapper.text()
    expect(text).toContain('还没有好友群')
    expect(text).not.toContain('未选好友群')
    expect(text).toContain('大厅')
    expect(text).toContain('战绩')
    expect(text).not.toContain('规则')
    wrapper.unmount()
  })
})

describe('AppHeader 有群', () => {
  it('显示当前群名与规则入口', async () => {
    const wrapper = await mountHeader([GROUP])
    const text = wrapper.text()
    expect(text).toContain('牌友群')
    expect(text).toContain('规则')
    expect(text).not.toContain('还没有好友群')
    wrapper.unmount()
  })
})
