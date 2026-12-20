// @vitest-environment jsdom
/**
 * 族信息胶囊（05 §4.5.2）：
 * - 升级(双扣)/掼蛋的「本局打」是整行唯一的大号金色主提示；
 * - 掼蛋的贡牌胶囊只在贡牌阶段（tribute.open）显示，阶段结束后收起。
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { ScoreView, TributeView, WildView } from '../../../types'
import TableChips from '../TableChips.vue'

const WILD: WildView = { suit: 'H', rank: 4, label: '♥4', desc: '逢人配（红桃级牌）' }

function mountChips(props: Record<string, unknown> = {}) {
  return mount(TableChips, {
    props: {
      family: 'guandan',
      seats: [],
      wild: WILD,
      ...props
    } as never
  })
}

describe('TableChips 族信息胶囊', () => {
  it('掼蛋「本局打」是唯一的大号金色徽标，数值放大', () => {
    const wrapper = mountChips()
    const level = wrapper.find('.table-chip-level')
    expect(level.exists()).toBe(true)
    expect(level.text().replace(/\s+/g, '')).toBe('本局打4')
    expect(level.find('.table-chip-value').classes()).toContain('text-gold-300')
    expect(wrapper.findAll('.table-chip-level')).toHaveLength(1)
    expect(level.attributes('title')).toContain('本局打 4')
  })

  it('升级(双扣)的「本局打」同样是大号金色徽标', () => {
    const score = { level_no: 7 } as unknown as ScoreView
    const wrapper = mountChips({ family: 'shuangkou', wild: null, score })
    const level = wrapper.find('.table-chip-level')
    expect(level.text().replace(/\s+/g, '')).toBe('本局打7')
    expect(wrapper.findAll('.table-chip-level')).toHaveLength(1)
  })

  it('贡牌胶囊只在贡牌阶段显示，阶段结束后收起', async () => {
    const tribute: TributeView = {
      mode: 'single',
      pairs: [{ from_seat: 1, to_seat: 0 }],
      resisted: false,
      first_lead: 0,
      open: true,
      tributed: [],
      returned: []
    }
    const wrapper = mountChips({ tribute })
    expect(wrapper.text()).toContain('贡牌')
    expect(wrapper.text()).toContain('单下·进行中')

    await wrapper.setProps({ tribute: { ...tribute, open: false } } as never)
    expect(wrapper.text()).not.toContain('贡牌')
    // 本局打与逢人配仍在
    expect(wrapper.find('.table-chip-level').exists()).toBe(true)
    expect(wrapper.text()).toContain('逢人配')
  })

  it('不进贡/抗贡（无贡牌阶段）不显示贡牌胶囊', () => {
    const tribute: TributeView = {
      mode: 'none',
      pairs: [],
      resisted: true,
      first_lead: 0,
      open: false
    }
    const wrapper = mountChips({ tribute })
    expect(wrapper.text()).not.toContain('贡牌')
  })
})
