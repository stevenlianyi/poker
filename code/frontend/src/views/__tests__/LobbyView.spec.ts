// @vitest-environment jsdom
/**
 * U6 桌面大厅无群态（05 §3 / §4.3，改正 #19）：
 * - 无群登录直接进大厅，只显示「凭邀请码入房」与「新建 / 管理好友群」；
 *   统计条、我的牌桌、创建牌桌与需群快速入口都不渲染；
 * - 输入有效 6 位邀请码按客队口径进 `/room/:code`，不自动加入群；
 * - 房主客队开关拒绝时显示错误、不跳转；
 * - 有群用户的大厅保持原布局（统计、我的牌桌、创建牌桌、规则入口）。
 */
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'

import RoomCreateModal from '../../components/RoomCreateModal.vue'
import { useAuthStore } from '../../stores/auth'
import { useGroupStore } from '../../stores/group'
import type { GroupInfo } from '../../types'
import LobbyView from '../LobbyView.vue'

const api = vi.hoisted(() => ({
  listGroups: vi.fn(),
  getPrefs: vi.fn(),
  listRooms: vi.fn(),
  roomByCode: vi.fn(),
  stats: vi.fn()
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
vi.mock('../../api/rooms', () => ({
  listRooms: api.listRooms,
  roomByCode: api.roomByCode,
  createRoom: vi.fn(),
  closeRoom: vi.fn()
}))
vi.mock('../../api/history', () => ({ stats: api.stats }))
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
      { path: '/room/:code', name: 'room', component: Blank }
    ]
  })
}

async function mountLobby(groups: GroupInfo[]) {
  api.listGroups.mockResolvedValue({ groups })
  api.getPrefs.mockResolvedValue({ prefs: PREF })
  api.listRooms.mockResolvedValue({ rooms: [] })
  api.stats.mockResolvedValue(null)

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
  const group = useGroupStore()
  group.reset()

  const router = makeRouter()
  await router.push('/')
  await router.isReady()

  const wrapper = mount(LobbyView, {
    global: {
      plugins: [pinia, router]
    }
  })
  await flushPromises()
  return { wrapper, router, group }
}

async function fillInvite(wrapper: ReturnType<typeof mount>, code: string) {
  const first = wrapper.findAll('input')[0]
  await first.setValue(code)
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('LobbyView 无群态', () => {
  it('只显示邀请码入房与建群入口，隐藏群数据与创建牌桌', async () => {
    const { wrapper } = await mountLobby([])
    const text = wrapper.text()
    expect(text).toContain('凭邀请码入房')
    expect(text).toContain('新建 / 管理好友群')
    expect(wrapper.findAll('input')).toHaveLength(6)
    expect(text).not.toContain('我的牌桌')
    expect(text).not.toContain('本群场次')
    expect(text).not.toContain('创建牌桌')
    expect(text).not.toContain('规则模板')
    expect(text).not.toContain('快速入口')
    expect(text).not.toContain('还没有牌桌')
    expect(wrapper.find('.action-bar').exists()).toBe(false)
    expect(wrapper.findComponent(RoomCreateModal).exists()).toBe(false)
    wrapper.unmount()
  })

  it('有效邀请码按客队进房，不加入群', async () => {
    api.roomByCode.mockResolvedValue({
      room: { room_code: '123456', room_name: '客队桌' },
      join: {
        is_member: false,
        can_join: true,
        can_spectate: true,
        need_guest_allow: false,
        message: ''
      }
    })
    const { wrapper, router, group } = await mountLobby([])
    await fillInvite(wrapper, '123456')

    expect(api.roomByCode).toHaveBeenCalledWith('123456')
    expect(router.currentRoute.value.name).toBe('room')
    expect(router.currentRoute.value.params.code).toBe('123456')
    expect(group.groups).toHaveLength(0)
    expect(api.listGroups).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('房主关闭客队时显示错误并停留大厅', async () => {
    api.roomByCode.mockResolvedValue({
      room: { room_code: '654321', room_name: '群内桌' },
      join: {
        is_member: false,
        can_join: false,
        can_spectate: false,
        need_guest_allow: true,
        message: ''
      }
    })
    const { wrapper, router } = await mountLobby([])
    await fillInvite(wrapper, '654321')

    expect(wrapper.text()).toContain('该牌桌不接待客队')
    expect(router.currentRoute.value.name).toBe('lobby')
    wrapper.unmount()
  })

  it('建群入口保留并跳转 /groups', async () => {
    const { wrapper, router } = await mountLobby([])
    const entry = wrapper
      .findAll('button')
      .find((button) => button.text().includes('新建 / 管理好友群'))
    expect(entry).toBeTruthy()
    await entry!.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.name).toBe('groups')
    wrapper.unmount()
  })
})

describe('LobbyView 有群回归', () => {
  it('保持统计、我的牌桌、创建牌桌与规则入口，邀请码卡仍在', async () => {
    const { wrapper, group } = await mountLobby([GROUP])
    const text = wrapper.text()
    expect(group.currentGroupCode).toBe('friends')
    expect(text).toContain('牌友群')
    expect(text).toContain('本群场次')
    expect(text).toContain('我的牌桌')
    expect(text).toContain('创建牌桌')
    expect(text).toContain('规则模板')
    expect(text).toContain('凭邀请码入房')
    expect(text).toContain('新建 / 管理')
    expect(wrapper.findAll('input')).toHaveLength(6)
    expect(wrapper.findComponent(RoomCreateModal).exists()).toBe(true)
    expect(api.listRooms).toHaveBeenCalledWith('friends')
    wrapper.unmount()
  })
})

describe('LobbyView 大厅自动刷新', () => {
  it('每 30 秒刷新牌桌，页面隐藏暂停、回到页面补一次、卸载后停止', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const { wrapper } = await mountLobby([GROUP])
      expect(api.listRooms).toHaveBeenCalledTimes(1)

      await vi.advanceTimersByTimeAsync(30_000)
      expect(api.listRooms).toHaveBeenCalledTimes(2)

      Object.defineProperty(document, 'hidden', { configurable: true, value: true })
      document.dispatchEvent(new Event('visibilitychange'))
      await vi.advanceTimersByTimeAsync(90_000)
      expect(api.listRooms).toHaveBeenCalledTimes(2)

      Object.defineProperty(document, 'hidden', { configurable: true, value: false })
      document.dispatchEvent(new Event('visibilitychange'))
      await vi.advanceTimersByTimeAsync(0)
      expect(api.listRooms).toHaveBeenCalledTimes(3)

      wrapper.unmount()
      await vi.advanceTimersByTimeAsync(90_000)
      expect(api.listRooms).toHaveBeenCalledTimes(3)
    } finally {
      Object.defineProperty(document, 'hidden', { configurable: true, value: false })
      vi.useRealTimers()
    }
  })
})
