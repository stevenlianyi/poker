// @vitest-environment jsdom
/**
 * U5 手机牌桌：
 * - 「整理牌」按钮在自己小条（手牌区上沿）可见可点，点击只切换 HandCards 展示列，
 *   不改手牌/legal、不发送任何 WS 动作；整理态传入 guandan 的顺子整理开关；
 * - 「更多」面板仍保留排序档位（主牌/点数/花色）。
 */
import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'

import ActionBar from '../../../components/table/ActionBar.vue'
import HandCards from '../../../components/table/HandCards.vue'
import { useGameStore } from '../../../stores/game'
import type { TrumpView } from '../../../types'
import { buildOrganizeCandidates } from '../../../utils/handCombos'
import MobileRoomView from '../MobileRoomView.vue'

const ws = vi.hoisted(() => ({
  sendMessage: vi.fn(() => true),
  openSocket: vi.fn(),
  closeSocket: vi.fn(),
  setMessageHandler: vi.fn(),
  setStatusHandler: vi.fn(),
  setOpenHandler: vi.fn(),
  setTerminalHandler: vi.fn()
}))

vi.mock('../../../api/ws', () => ws)

const STRAIGHT = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0']
const NINES = ['S9#0', 'S9#1', 'H9#0', 'H9#1', 'C9#0', 'C9#1', 'D9#0', 'D9#1']
const HAND = [...STRAIGHT, ...NINES]

const TRUMP: TrumpView = {
  mode: 'suit',
  no_trump: false,
  level: 7,
  level_label: '7',
  suit: 'S',
  suit_name: '黑桃',
  suit_glyph: '♠',
  level_as_trump: false,
  trump_count: 18
}

function seat(seatIndex: number) {
  const mine = seatIndex === 0
  return {
    seat: seatIndex,
    occupied: mine,
    login_id: mine ? 'me' : null,
    display_name: mine ? '我' : '',
    is_host: mine,
    is_guest: false,
    team_no: null,
    ready: mine,
    connected: mine,
    hand_count: mine ? HAND.length : 0,
    reveal: { bright: 0, dim: 0 },
    bright_cards: [],
    round_score: 0,
    total_score: 0,
    spectator_count: 0
  }
}

const MobileSheetStub = defineComponent({
  props: { open: Boolean },
  setup(props, { slots }) {
    return () => (props.open ? h('div', { class: 'sheet-stub' }, slots.default?.()) : null)
  }
})

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/',
        name: 'lobby',
        component: defineComponent({ render: () => h('div') })
      },
      {
        path: '/room/:code',
        name: 'room',
        component: defineComponent({ render: () => h('div') })
      }
    ]
  })
}

async function mountMobile(
  family: string,
  extra: Record<string, unknown> = {},
  handOverride: string[] = HAND
) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const game = useGameStore()
  const hand = [...handOverride]
  const legal = { actions: [] }
  game.snapshot = {
    status: 'playing',
    phase: 'play',
    self_seat: 0,
    turn: 0,
    hand,
    seats: [seat(0), seat(1), seat(2), seat(3)],
    legal,
    room: { rule_family_code: family },
    ...extra
  } as never
  const router = makeRouter()
  // 路由本身不带房间码，避免 mount 时 enterRoom() 把上面注入的测试快照清空
  await router.push('/')
  await router.isReady()
  const wrapper = mount(MobileRoomView, {
    props: { code: '' },
    global: {
      plugins: [pinia, router],
      stubs: {
        LandscapeGate: true,
        MobileSheet: MobileSheetStub,
        MobileSeatChip: true,
        ActionBar: true,
        ExposedZone: true,
        ChatDrawer: true,
        ResultModal: true,
        GameOverOverlay: true,
        SpectatePanel: true
      }
    }
  })
  return { wrapper, game, hand, legal }
}

describe('MobileRoomView 整理牌与排序（U5）', () => {
  beforeEach(() => {
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn()
    })) as unknown as typeof window.matchMedia
    ws.sendMessage.mockClear()
    ws.openSocket.mockClear()
  })

  it.each(['guandan', 'shuangkou', 'gongzhu'])(
    '%s：整理牌按钮在自家小条可见，点击循环组合候选、不改手牌/legal、不发 WS',
    async (family) => {
      const { wrapper, game, hand, legal } = await mountMobile(family)
      const organize = wrapper.find('.m-self-bar .organize-btn')
      expect(organize.exists()).toBe(true)
      expect(organize.text()).toBe('整理牌')
      expect(organize.attributes('aria-pressed')).toBe('false')
      const expected = buildOrganizeCandidates(hand, family, game.trump, game.wild)
      expect(expected.length).toBeGreaterThan(1)
      const title = `整理牌：共 ${expected.length} 种组合，按一次开始整理`
      expect(organize.attributes('aria-label')).toBe(title)
      expect(organize.attributes('title')).toBe(title)

      ws.sendMessage.mockClear()
      ws.openSocket.mockClear()
      await organize.trigger('click')
      await nextTick()
      expect(organize.attributes('aria-pressed')).toBe('true')
      expect(organize.text()).toBe(expected[0].label)
      const handCards = wrapper.findComponent(HandCards)
      expect(handCards.props('organizeCandidate')?.key).toBe(expected[0].key)
      expect(
        wrapper
          .findAll('[data-column-kind]')
          .some((column) => column.attributes('data-column-kind') !== 'normal')
      ).toBe(true)
      expect(game.snapshot?.hand).toEqual(hand)
      expect(game.snapshot?.legal).toEqual(legal)
      expect(ws.sendMessage).not.toHaveBeenCalled()
      expect(ws.openSocket).not.toHaveBeenCalled()

      // 再按一次切到下一条候选；手机端保持可见入口
      await organize.trigger('click')
      await nextTick()
      expect(organize.attributes('aria-pressed')).toBe('true')
      expect(organize.text()).toBe(expected[1].label)
      expect(handCards.props('organizeCandidate')?.key).toBe(expected[1].key)
      wrapper.unmount()
    }
  )

  it('「更多」仍保留主牌/点数/花色排序档位，点排序会退出整理且只改排序不改牌', async () => {
    const { wrapper, game } = await mountMobile('shuangkou', { trump: TRUMP })
    const organize = wrapper.find('.m-self-bar .organize-btn')
    await organize.trigger('click')
    await nextTick()
    expect(wrapper.findComponent(HandCards).props('organizeCandidate')).not.toBeNull()
    await wrapper.find('button[aria-label="更多"]').trigger('click')
    await nextTick()
    const chips = wrapper.findAll('.sheet-stub .sort-chip')
    expect(chips.map((chip) => chip.text())).toEqual(['主牌', '点数', '花色'])
    await chips[2].trigger('click')
    await nextTick()
    expect(wrapper.findComponent(HandCards).props('sortMode')).toBe('suit')
    expect(wrapper.findComponent(HandCards).props('organizeCandidate')).toBeNull()
    expect(organize.attributes('aria-pressed')).toBe('false')
    expect(organize.text()).toBe('整理牌')
    expect(game.snapshot?.hand).toEqual(HAND)
    wrapper.unmount()
  })

  it('没有可整理组合时整理牌按钮禁用并提示', async () => {
    const { wrapper } = await mountMobile('guandan', {}, ['S3#0', 'H5#0', 'C7#0', 'D9#0'])
    const organize = wrapper.find('.m-self-bar .organize-btn')
    expect(organize.attributes('disabled')).toBeDefined()
    expect(organize.attributes('title')).toBe('整理牌：当前手牌没有可整理组合')
    wrapper.unmount()
  })
})

describe('MobileRoomView 亮主竞拍（U8）', () => {
  const SKIP = { action: 'reveal_trump', cards: [], label: '不亮主' }

  beforeEach(() => {
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn()
    })) as unknown as typeof window.matchMedia
    ws.sendMessage.mockClear()
    ws.openSocket.mockClear()
  })

  it('BID 阶段 turn=null 可交互；compact 竞拍面板可见；本人提交后立即禁用', async () => {
    const { wrapper, game } = await mountMobile('shuangkou', {
      phase: 'bid',
      turn: null,
      bid: {
        open: true,
        seats: [0, 1, 2, 3],
        submitted: [],
        pending: [0, 1, 2, 3],
        bids: [],
        deadline: null
      },
      legal: { actions: [SKIP] }
    })
    game.connected = true
    await nextTick()
    const bar = wrapper.findComponent(ActionBar)
    expect(bar.props('interactive')).toBe(true)
    expect(bar.props('bidSubmitted')).toBe(false)
    const panel = wrapper.find('.bid-panel')
    expect(panel.exists()).toBe(true)
    expect(panel.classes()).toContain('bid-panel-compact')
    expect(panel.find('.bid-title').text()).toBe('亮主中 · 已提交 0/4')

    ws.sendMessage.mockClear()
    expect(game.bid(SKIP)).toBe(true)
    await nextTick()
    expect(bar.props('bidSubmitted')).toBe(true)
    expect(bar.props('interactive')).toBe(false)
    expect(wrapper.find('.bid-title').text()).toBe('亮主中 · 已提交 1/4')
    wrapper.unmount()
  })
})

describe('MobileRoomView 轮次等待提示', () => {
  beforeEach(() => {
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn()
    })) as unknown as typeof window.matchMedia
  })

  it('不是本人轮次时把当前出牌人昵称传给动作条', async () => {
    const seats = [
      seat(0),
      seat(1),
      seat(2),
      {
        ...seat(3),
        occupied: true,
        login_id: 'b',
        display_name: '柏瑞琴',
        hand_count: HAND.length
      }
    ]
    const { wrapper, game } = await mountMobile('guandan', { turn: 3, seats })
    game.connected = true
    await nextTick()
    const bar = wrapper.findComponent(ActionBar)
    expect(bar.props('waitingFor')).toBe('柏瑞琴')
    expect(wrapper.findComponent(HandCards).props('interactive')).toBe(false)
    wrapper.unmount()
  })

  it('牌桌抬头显示醒目的「本局打几」徽标（掼蛋/升级(双扣)），拱猪不显示', async () => {
    const guandan = await mountMobile('guandan', {
      wild: { suit: 'H', rank: 4, label: '♥4', desc: '逢人配（红桃级牌）' },
      score: { level_no: 4 },
      tribute: {
        mode: 'single',
        pairs: [],
        resisted: false,
        first_lead: 0,
        open: false
      }
    })
    const badge = guandan.wrapper.find('.m-level-badge')
    expect(badge.exists()).toBe(true)
    expect(badge.text().replace(/\s+/g, '')).toBe('打4')
    expect(badge.attributes('title')).toContain('本局打 4')
    guandan.wrapper.unmount()

    const shuangkou = await mountMobile('shuangkou', { score: { level_no: 7 } })
    expect(shuangkou.wrapper.find('.m-level-badge').text().replace(/\s+/g, '')).toBe('打7')
    shuangkou.wrapper.unmount()

    const gongzhu = await mountMobile('gongzhu')
    expect(gongzhu.wrapper.find('.m-level-badge').exists()).toBe(false)
    gongzhu.wrapper.unmount()
  })
})
