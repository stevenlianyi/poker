// @vitest-environment jsdom
/**
 * U5：375×667 竖屏进牌桌仍只出横屏引导（05 §4.9 / §7）。
 */
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import LandscapeGate from '../LandscapeGate.vue'

const originalMatchMedia = window.matchMedia

function mockMatchMedia(matches: boolean): void {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn()
  })) as unknown as typeof window.matchMedia
}

afterEach(() => {
  window.matchMedia = originalMatchMedia
})

describe('LandscapeGate 竖屏引导', () => {
  it('竖屏显示「把手机横过来打牌」', async () => {
    mockMatchMedia(false)
    const wrapper = mount(LandscapeGate)
    await wrapper.vm.$nextTick()
    expect(wrapper.text()).toContain('把手机横过来打牌')
    wrapper.unmount()
  })

  it('横屏不显示引导', async () => {
    mockMatchMedia(true)
    const wrapper = mount(LandscapeGate)
    await wrapper.vm.$nextTick()
    expect(wrapper.text()).not.toContain('把手机横过来打牌')
    wrapper.unmount()
  })
})
