// @vitest-environment jsdom
/**
 * 桌面自家小条「整理牌」按钮（05 §4.5.4，改正 #16）：
 * 三族均可见可点；按钮位于排序 chip 之后；点击只切换手牌展示列，
 * 不改牌 ID/legal/排序，不发送任何 WS 消息。
 */
import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'

import ActionBar from '../../components/table/ActionBar.vue'
import HandCards from '../../components/table/HandCards.vue'
import { useGameStore } from '../../stores/game'
import { buildOrganizeCandidates } from '../../utils/handCombos'
import RoomView from '../RoomView.vue'

const ws = vi.hoisted(() => ({
  sendMessage: vi.fn(() => true),
  openSocket: vi.fn(),
  closeSocket: vi.fn(),
  setMessageHandler: vi.fn(),
  setStatusHandler: vi.fn(),
  setOpenHandler: vi.fn(),
  setTerminalHandler: vi.fn()
}))

vi.mock('../../api/ws', () => ws)

const NINES = [
  'S9#0',
  'S9#1',
  'H9#0',
  'H9#1',
  'C9#0',
  'C9#1',
  'D9#0',
  'D9#1'
]
const STRAIGHT = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0']
const HAND = [...STRAIGHT, ...NINES]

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

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/',
        name: 'lobby',
        component: defineComponent({ render: () => h('div') })
      }
    ]
  })
}

async function mountRoom(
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
  await router.push('/')
  await router.isReady()
  const wrapper = mount(RoomView, {
    props: { code: '' },
    global: {
      plugins: [pinia, router],
      stubs: {
        ScoreBoard: true,
        SeatBox: true,
        TrickArea: true,
        ExposedZone: true,
        TableChips: true,
        ActionBar: true,
        ChatDrawer: true,
        ResultModal: true,
        GameOverOverlay: true,
        SpectatePanel: true
      }
    }
  })
  return { wrapper, game, hand, legal }
}

describe('RoomView 整理牌按钮（05 v0.9 §4.5.4，改正 #21）', () => {
  beforeEach(() => {
    ws.sendMessage.mockClear()
    ws.openSocket.mockClear()
  })

  it('自家小条排序 chip 之后出现整理牌按钮，带当前组合数提示', async () => {
    const { wrapper } = await mountRoom('guandan')
    const buttons = wrapper.findAll('.self-bar .sort-chip')
    expect(buttons.map((button) => button.text())).toEqual(['点数', '花色', '整理牌'])
    const organize = buttons[buttons.length - 1]
    expect(organize.classes()).toContain('organize-btn')
    expect(organize.attributes('aria-pressed')).toBe('false')
    const expected = buildOrganizeCandidates(HAND, 'guandan', null, null)
    const title = `整理牌：共 ${expected.length} 种组合，按一次开始整理`
    expect(organize.attributes('aria-label')).toBe(title)
    expect(organize.attributes('title')).toBe(title)
    wrapper.unmount()
  })

  it.each(['guandan', 'shuangkou', 'gongzhu'])(
    '%s：按钮可见可点，点击循环组合候选，只切换展示、不改手牌/legal、不发 WS',
    async (family) => {
      const { wrapper, game, hand, legal } = await mountRoom(family)
      const organize = wrapper.find('.self-bar .organize-btn')
      expect(organize.exists()).toBe(true)
      const expected = buildOrganizeCandidates(hand, family, game.trump, game.wild)
      expect(expected.length).toBeGreaterThan(1)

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

      // 再按一次切到下一条候选（不再只是开关）
      await organize.trigger('click')
      await nextTick()
      expect(organize.attributes('aria-pressed')).toBe('true')
      expect(organize.text()).toBe(expected[1].label)
      expect(handCards.props('organizeCandidate')?.key).toBe(expected[1].key)
      expect(ws.sendMessage).not.toHaveBeenCalled()
      wrapper.unmount()
    }
  )

  it('点排序按钮退出整理并切到该排序', async () => {
    const { wrapper } = await mountRoom('guandan')
    const organize = wrapper.find('.self-bar .organize-btn')
    const hand = wrapper.findComponent(HandCards)
    await organize.trigger('click')
    await nextTick()
    expect(organize.attributes('aria-pressed')).toBe('true')
    expect(hand.props('organizeCandidate')).not.toBeNull()

    const suitChip = wrapper
      .findAll('.self-bar .sort-chip')
      .find((button) => button.text() === '花色')!
    await suitChip.trigger('click')
    await nextTick()
    expect(hand.props('sortMode')).toBe('suit')
    expect(hand.props('organizeCandidate')).toBeNull()
    expect(organize.attributes('aria-pressed')).toBe('false')
    expect(organize.text()).toBe('整理牌')
    expect(wrapper.findAll('[data-column-kind]:not([data-column-kind="normal"])')).toHaveLength(0)
    wrapper.unmount()
  })

  it('没有可整理组合时按钮禁用并提示', async () => {
    const { wrapper } = await mountRoom('guandan', {}, ['S3#0', 'H5#0', 'C7#0', 'D9#0'])
    const organize = wrapper.find('.self-bar .organize-btn')
    expect(organize.attributes('disabled')).toBeDefined()
    expect(organize.attributes('aria-label')).toBe('整理牌：当前手牌没有可整理组合')
    expect(organize.attributes('title')).toBe('整理牌：当前手牌没有可整理组合')
    await organize.trigger('click')
    await nextTick()
    expect(organize.attributes('aria-pressed')).toBe('false')
    expect(wrapper.findComponent(HandCards).props('organizeCandidate')).toBeNull()
    wrapper.unmount()
  })
})

describe('RoomView 亮主竞拍（U8）', () => {
  const SKIP = { action: 'reveal_trump', cards: [], label: '不亮主' }

  it('BID 阶段 turn=null 时仍可交互；本人提交后立即禁用并显示竞拍面板', async () => {
    const { wrapper, game } = await mountRoom('shuangkou', {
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
    expect(wrapper.find('.bid-title').text()).toBe('亮主中 · 已提交 0/4')
    expect(wrapper.find('.bid-deadline').exists()).toBe(false)

    ws.sendMessage.mockClear()
    expect(game.bid(SKIP)).toBe(true)
    await nextTick()
    expect(bar.props('bidSubmitted')).toBe(true)
    expect(bar.props('interactive')).toBe(false)
    expect(wrapper.find('.bid-title').text()).toBe('亮主中 · 已提交 1/4')
    wrapper.unmount()
  })
})

describe('RoomView 轮次等待提示', () => {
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
    const { wrapper, game } = await mountRoom('guandan', { turn: 3, seats })
    game.connected = true
    await nextTick()
    const bar = wrapper.findComponent(ActionBar)
    expect(bar.props('waitingFor')).toBe('柏瑞琴')
    // 非本人轮次不允许预选：避免「有取消选择、没有出牌」的误导（v0.3.5 后试玩修订）
    expect(wrapper.findComponent(HandCards).props('interactive')).toBe(false)
    wrapper.unmount()
  })

  it('本人轮次手牌可点选', async () => {
    const { wrapper, game } = await mountRoom('guandan')
    game.connected = true
    await nextTick()
    expect(wrapper.findComponent(HandCards).props('interactive')).toBe(true)
    wrapper.unmount()
  })
})

describe('RoomView 出完标记', () => {
  it('自己出完后自家小条与手牌区都显示「已出完 · 上游」', async () => {
    const seats = [
      { ...seat(0), rank: 1, hand_count: 0 },
      seat(1),
      seat(2),
      seat(3)
    ]
    const { wrapper } = await mountRoom('guandan', { seats, hand: [] })
    expect(wrapper.find('.self-bar').text()).toContain('已出完 · 上游')
    expect(wrapper.find('.hand-row').text()).toContain('已出完 · 上游')
    wrapper.unmount()
  })
})
