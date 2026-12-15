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
