// @vitest-environment jsdom
/**
 * U3：掼蛋「过」按钮来自服务端 `legal.actions`（05 §4.5.2 / §4.5.5）。
 *
 * 跟牌阶段服务端下发 `action=pass` → 渲染显式次级按钮并把 `label` 原样展示；
 * 领出阶段服务端不下发 → 不出现「过」，前端不本地推断。
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { LegalAction } from '../../../types'
import ActionBar from '../ActionBar.vue'

const PASS: LegalAction = { action: 'pass', cards: [], label: '过' }
const PLAY: LegalAction = { action: 'play', cards: ['S3#0'], label: '单张 黑桃3' }

function mountBar(legal: LegalAction[]) {
  return mount(ActionBar, {
    props: { legal, interactive: true, connected: true, phase: 'play' }
  })
}

describe('U3 ActionBar：掼蛋过按钮', () => {
  it('跟牌时 legal 含 pass 才显示显式「过」按钮，点击发出 act', async () => {
    const wrapper = mountBar([PLAY, PASS])
    const passButtons = wrapper.findAll('.action-pass')
    expect(passButtons).toHaveLength(1)
    expect(passButtons[0].text()).toBe('过')
    const allPassText = wrapper.findAll('button').filter((button) => button.text() === '过')
    expect(allPassText).toHaveLength(1)
    await passButtons[0].trigger('click')
    expect(wrapper.emitted('act')?.[0]?.[0]).toEqual(PASS)
  })

  it('领出阶段 legal 不含 pass 时不显示「过」，不本地推断', () => {
    const wrapper = mountBar([PLAY])
    expect(wrapper.find('.action-pass').exists()).toBe(false)
    expect(wrapper.findAll('button').filter((button) => button.text() === '过')).toHaveLength(0)
  })

  it('按钮文案取服务端 label', () => {
    const wrapper = mountBar([{ action: 'pass', cards: [], label: '过牌' }])
    expect(wrapper.find('.action-pass').text()).toBe('过牌')
  })
})

describe('U8 ActionBar：升级亮主竞拍', () => {
  const BIDS: LegalAction[] = [
    { action: 'reveal_trump', cards: ['S7#0'], label: '亮主 ♠7（黑桃）', count: 1, suit: 'S' },
    { action: 'counter_trump', cards: [], label: '不亮主' }
  ]

  function mountBidBar(extra: Record<string, unknown> = {}) {
    return mount(ActionBar, {
      props: {
        legal: BIDS,
        interactive: true,
        connected: true,
        phase: 'bid',
        ...extra
      }
    })
  }

  it('未提交时按服务端 legal 列出全部亮主/反主/不亮主候选（文案原样）', async () => {
    const wrapper = mountBidBar()
    const buttons = wrapper.findAll('.action-bid')
    expect(buttons.map((button) => button.text())).toEqual(['亮主 ♠7（黑桃）', '不亮主'])
    expect(buttons.every((button) => !button.attributes('disabled'))).toBe(true)
    await buttons[1].trigger('click')
    expect(wrapper.emitted('act')?.[0]?.[0]).toEqual(BIDS[1])
  })

  it('本人提交后按钮消失并置「已提交」（即使旧 legal 还在）', () => {
    const wrapper = mountBidBar({ bidSubmitted: true })
    expect(wrapper.findAll('.action-bid')).toHaveLength(0)
    expect(wrapper.find('.action-bid-done').text()).toBe('已提交')
    expect(wrapper.text()).toContain('已提交亮主，等待其他玩家')
    expect(wrapper.text()).not.toContain('轮到你')
  })

  it('不可交互时亮主候选禁用', () => {
    const wrapper = mountBidBar({ interactive: false })
    const buttons = wrapper.findAll('.action-bid')
    expect(buttons).toHaveLength(2)
    expect(buttons.every((button) => button.attributes('disabled') !== undefined)).toBe(true)
  })
})

describe('升级完全缺门：任选 N 张出牌', () => {
  const FREE: LegalAction = {
    action: 'play',
    cards: [],
    count: 2,
    open: true,
    kind: 'discard',
    label: '出牌（任选 2 张）'
  }

  function mountVoid(selected: string[]) {
    return mount(ActionBar, {
      props: {
        legal: [PLAY, FREE],
        selected,
        interactive: true,
        connected: true,
        phase: 'play'
      }
    })
  }

  it('选满任意 2 张即可提交，按钮文案取服务端任选动作', async () => {
    const wrapper = mountVoid(['C6#0', 'S7#0'])
    const submit = wrapper.findAll('button').find((button) => button.text().includes('出牌'))
    expect(submit).toBeTruthy()
    expect(submit?.text()).toContain('出牌（任选 2 张）')
    expect(submit?.attributes('disabled')).toBeUndefined()
    await submit?.trigger('click')
    expect(wrapper.emitted('submit')).toHaveLength(1)
  })

  it('张数不符时禁用并提示，不允许只选一张或空选', () => {
    const one = mountVoid(['C6#0'])
    expect(one.text()).toContain('需选 2 张（已选 1 张）')
    const submitOne = one.findAll('button').find((button) => button.text().includes('出牌'))
    expect(submitOne?.attributes('disabled')).toBeDefined()

    const none = mountVoid([])
    expect(none.text()).toContain('缺门：可任选 2 张牌')
    const submitNone = none.findAll('button').find((button) => button.text().includes('出牌'))
    expect(submitNone?.attributes('disabled')).toBeDefined()
  })

  it('领出 open 动作允许提交不在具体候选里的组合（如 A♠K♠ 甩牌）', async () => {
    const OPEN: LegalAction = { action: 'play', cards: [], open: true, kind: 'throw', label: '出牌' }
    const wrapper = mount(ActionBar, {
      props: {
        legal: [PLAY, OPEN],
        selected: ['SA#0', 'SK#0'],
        interactive: true,
        connected: true,
        phase: 'play'
      }
    })
    const submit = wrapper.findAll('button').find((button) => button.text().includes('出牌'))
    expect(submit?.text()).toBe('出牌')
    expect(submit?.attributes('disabled')).toBeUndefined()
    await submit?.trigger('click')
    expect(wrapper.emitted('submit')).toHaveLength(1)
  })
})

describe('等待轮次：点名当前出牌人（v0.3.4 后试玩反馈）', () => {
  function mountWait(extra: Record<string, unknown> = {}) {
    return mount(ActionBar, {
      props: {
        legal: [],
        interactive: false,
        connected: true,
        phase: 'play',
        waitingFor: '柏瑞琴',
        ...extra
      }
    })
  }

  it('非本人轮次显示「等待 柏瑞琴 出牌」，不渲染出牌按钮', () => {
    const wrapper = mountWait()
    expect(wrapper.text()).toContain('等待 柏瑞琴 出牌')
    expect(wrapper.text()).not.toContain('等待其他玩家')
    expect(
      wrapper.findAll('button').filter((button) => button.text().includes('出牌'))
    ).toHaveLength(0)
  })

  it('没有当前出牌人时退回「等待其他玩家」', () => {
    const wrapper = mountWait({ waitingFor: '' })
    expect(wrapper.text()).toContain('等待其他玩家')
  })

  it('非出牌阶段（贡牌等）不点名「等待 X 出牌」', () => {
    const wrapper = mountWait({ phase: 'tribute' })
    expect(wrapper.text()).toContain('等待其他玩家')
    expect(wrapper.text()).not.toContain('等待 柏瑞琴 出牌')
  })

  it('轮到自己但 legal 为空时提示异常可刷新，不伪装成等待其他玩家', () => {
    const wrapper = mountWait({ interactive: true })
    expect(wrapper.text()).toContain('轮到你，但服务端没有给出可出的牌')
    expect(wrapper.text()).not.toContain('等待其他玩家')
  })
})

describe('任选提交 open 动作（掼蛋 / 升级甩牌）', () => {
  const TRIPLE: LegalAction = {
    action: 'play',
    cards: ['S6#0', 'H6#0', 'C6#0'],
    kind: 'triple',
    label: '三同张 黑桃6 红桃6 梅花6'
  }
  const OPEN: LegalAction = { action: 'play', cards: [], open: true, label: '出牌' }
  const PASS: LegalAction = { action: 'pass', cards: [], label: '过' }

  it('选中牌不在具体候选里时用 open 兜底，出牌按钮可点', async () => {
    const wrapper = mount(ActionBar, {
      props: {
        legal: [TRIPLE, OPEN, PASS],
        selected: ['H6#0', 'C6#0', 'D6#0'],
        interactive: true,
        connected: true,
        phase: 'play'
      }
    })
    const submit = wrapper.findAll('button').find((button) => button.text() === '出牌')
    expect(submit).toBeTruthy()
    expect(submit?.attributes('disabled')).toBeUndefined()
    await submit?.trigger('click')
    expect(wrapper.emitted('submit')).toHaveLength(1)
  })

  it('选中牌匹配具体候选时仍显示候选 label（优先于 open）', () => {
    const wrapper = mount(ActionBar, {
      props: {
        legal: [TRIPLE, OPEN, PASS],
        selected: ['S6#0', 'H6#0', 'C6#0'],
        interactive: true,
        connected: true,
        phase: 'play'
      }
    })
    expect(wrapper.text()).toContain('三同张 黑桃6 红桃6 梅花6')
  })
})

describe('掼蛋接风提示', () => {
  it('非本人接风领出位等待时点名「等待 X 接风领出」', () => {
    const wrapper = mount(ActionBar, {
      props: {
        legal: [],
        interactive: false,
        connected: true,
        phase: 'play',
        waitingFor: '刘畅',
        relay: true
      }
    })
    expect(wrapper.text()).toContain('等待 刘畅 接风领出')
    expect(wrapper.text()).not.toContain('Enter 出牌')
    wrapper.unmount()
  })

  it('本人接风时提示「轮到你接风领出」', () => {
    const wrapper = mount(ActionBar, {
      props: {
        legal: [PLAY],
        interactive: true,
        connected: true,
        phase: 'play',
        relay: true
      }
    })
    expect(wrapper.text()).toContain('轮到你接风领出')
    wrapper.unmount()
  })
})
