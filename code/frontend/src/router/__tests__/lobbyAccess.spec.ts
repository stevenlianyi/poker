// @vitest-environment jsdom
/**
 * U6 路由与守卫（05 §3，改正 #19）：
 * - 桌面与手机的 `/` 都不再挂 `requiresGroup`，无群用户可直达大厅；
 * - `/rules` 等群内功能仍要求已选群，无群跳 `/groups`；
 * - `/room/:code` 客队可进（不要求群成员）。
 */
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import { installGuards } from '../guards'
import { useAuthStore } from '../../stores/auth'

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

function makeRouter() {
  const Blank = defineComponent({ render: () => h('div') })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', name: 'login', component: Blank, meta: { public: true, bare: true } },
      { path: '/groups', name: 'groups', component: Blank },
      { path: '/', name: 'lobby', component: Blank },
      { path: '/rules', name: 'rules', component: Blank, meta: { requiresGroup: true } },
      { path: '/room/:code', name: 'room', component: Blank, props: true, meta: { bare: true } }
    ]
  })
  installGuards(router)
  return router
}

beforeEach(() => {
  vi.clearAllMocks()
  api.listGroups.mockResolvedValue({ groups: [] })
  api.getPrefs.mockResolvedValue({ prefs: PREF })
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.token = 'test-token'
  auth.applyUser({
    login_id: 'newbie',
    nick_name: '新用户',
    avatar_id: '',
    role_name: '普通用户',
    role: 'member',
    active_flag: '1'
  })
  auth.sessionChecked = true
})

describe('路由 meta', () => {
  it('桌面与手机的 / 都不再要求已有群，/rules 仍然要求', async () => {
    const desktop = (await import('../index')).default
    const mobile = (await import('../../mobile/router')).default

    const desktopLobby = desktop.getRoutes().find((route) => route.name === 'lobby')
    const desktopRules = desktop.getRoutes().find((route) => route.name === 'rules')
    const desktopRoom = desktop.getRoutes().find((route) => route.name === 'room')
    expect(desktopLobby?.meta.requiresGroup).toBeFalsy()
    expect(desktopRules?.meta.requiresGroup).toBe(true)
    expect(desktopRoom?.meta.requiresGroup).toBeFalsy()

    const mobileLobby = mobile.getRoutes().find((route) => route.name === 'lobby')
    const mobileRoom = mobile.getRoutes().find((route) => route.name === 'room')
    expect(mobileLobby?.meta.requiresGroup).toBeFalsy()
    expect(mobileRoom?.meta.requiresGroup).toBeFalsy()
  })
})

describe('守卫无群访问', () => {
  it('无群可进大厅与客队牌桌，群内功能仍跳 /groups', async () => {
    const router = makeRouter()
    await router.push('/')
    expect(router.currentRoute.value.name).toBe('lobby')

    await router.push('/room/123456')
    expect(router.currentRoute.value.name).toBe('room')
    expect(router.currentRoute.value.params.code).toBe('123456')

    await router.push('/rules')
    expect(router.currentRoute.value.name).toBe('groups')
  })
})
