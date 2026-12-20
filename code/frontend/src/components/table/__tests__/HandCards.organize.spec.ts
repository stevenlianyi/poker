// @vitest-environment jsdom
/**
 * 整理牌交互（05 v0.9 §4.5.4，改正 #21）：
 * 在 DOM 中点击组合列，校验固定张数组合列整组选中/变体循环、长度可变组合列
 * （炸弹/拖拉机）先整组再拆选、切换候选收起展开列/保留选中，且不发动作、
 * 不改牌 ID/排序档；按钮接线与父组件一致（父组件循环候选并传入当前候选）。
 */
import { computed, defineComponent, h, nextTick, ref } from 'vue'
import { mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { TrumpView, WildView } from '../../../types'
import { buildComboVariants, buildOrganizeCandidates } from '../../../utils/handCombos'
import HandCards from '../HandCards.vue'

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

function mountHarness(
  props: Record<string, unknown>,
  options: { family?: string; candidateIndex?: number } = {}
) {
  const selected = ref<string[]>([])
  const cards = [...(props.cards as string[])]
  const family = options.family || 'guandan'
  const trump = (props.trump ?? null) as TrumpView | null
  const wild = (props.wild ?? null) as WildView | null
  const candidates = buildOrganizeCandidates(cards, family, trump, wild)
  const initialKey =
    options.candidateIndex !== undefined ? candidates[options.candidateIndex]?.key ?? null : null
  const organizeKey = ref<string | null>(initialKey)
  const candidate = computed(
    () => candidates.find((item) => item.key === organizeKey.value) || null
  )
  const Wrapper = defineComponent({
    setup() {
      return () =>
        h('div', [
          h(
            'button',
            {
              type: 'button',
              class: 'organize-btn',
              onClick: () => {
                if (!candidates.length) return
                if (organizeKey.value === null) {
                  organizeKey.value = candidates[0].key
                  return
                }
                const index = candidates.findIndex((item) => item.key === organizeKey.value)
                organizeKey.value = candidates[(index + 1) % candidates.length]?.key ?? null
              }
            },
            candidate.value?.label || '整理牌'
          ),
          h(HandCards, {
            ...props,
            cards,
            selected: selected.value,
            organizeCandidate: candidate.value,
            'onUpdate:selected': (value: string[]) => {
              selected.value = value
            }
          })
        ])
    }
  })
  const wrapper = mount(Wrapper)
  return { wrapper, cards, selected, organizeKey, candidate, candidates }
}

function columnKinds(wrapper: VueWrapper): string[] {
  return wrapper
    .findAll('[data-column-kind]')
    .map((column) => String(column.attributes('data-column-kind')))
}

function columnCardIds(wrapper: VueWrapper, kind: string): string[][] {
  return wrapper.findAll(`[data-column-kind="${kind}"]`).map((column) =>
    column
      .findAll('[data-card-id]')
      .map((card) => String(card.attributes('data-card-id')))
  )
}

describe('HandCards 整理牌组合循环（05 v0.9 §4.5.4）', () => {
  it('3-9 顺子窗口：按一次出一种并循环 3-7 → 4-8 → 5-9', async () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', 'H8#0', 'C9#0']
    const { wrapper, candidates } = mountHarness({
      cards,
      sortMode: 'rank',
      showHeader: false
    })
    expect(candidates.filter((item) => item.kind === 'straight').map((item) => item.label)).toEqual([
      '顺子 3-7',
      '顺子 4-8',
      '顺子 5-9'
    ])
    const button = wrapper.find('button.organize-btn')
    await button.trigger('click')
    await nextTick()
    expect(button.text()).toBe('顺子 3-7')
    expect(columnKinds(wrapper)).toEqual(['normal', 'normal', 'straight'])
    expect(columnCardIds(wrapper, 'straight')).toEqual([
      ['S7#0', 'D6#0', 'C5#0', 'H4#0', 'S3#0']
    ])

    await button.trigger('click')
    await nextTick()
    expect(button.text()).toBe('顺子 4-8')
    expect(columnKinds(wrapper)).toEqual(['normal', 'straight', 'normal'])
    expect(columnCardIds(wrapper, 'straight')).toEqual([
      ['H8#0', 'S7#0', 'D6#0', 'C5#0', 'H4#0']
    ])

    await button.trigger('click')
    await nextTick()
    expect(button.text()).toBe('顺子 5-9')
    expect(columnCardIds(wrapper, 'straight')).toEqual([
      ['C9#0', 'H8#0', 'S7#0', 'D6#0', 'C5#0']
    ])

    await button.trigger('click')
    await nextTick()
    expect(button.text()).toBe('顺子 3-7')
    wrapper.unmount()
  })

  it('固定张数组合列：点列整组选中，重复点循环同构花色/副本', async () => {
    const cards = ['H3#0', 'D3#0', 'S4#0', 'H4#0', 'D5#0', 'H6#0', 'S7#0', 'D7#0']
    const { wrapper, selected, candidates } = mountHarness(
      { cards, sortMode: 'rank', showHeader: false },
      { candidateIndex: 0 }
    )
    const candidate = candidates[0]
    expect(candidate.kind).toBe('straight')
    const variants = buildComboVariants(candidate, cards, null)
    expect(variants.length).toBeGreaterThan(1)
    expect(wrapper.find('button.organize-btn').text()).toBe('顺子 3-7')

    const clickCombo = async () => {
      await wrapper.find('[data-column-kind="straight"] [data-card-id]').trigger('click')
      await nextTick()
    }

    await clickCombo()
    expect([...selected.value].sort()).toEqual([...variants[0]].sort())
    expect([...columnCardIds(wrapper, 'straight')[0]].sort()).toEqual(
      [...selected.value].sort()
    )
    await clickCombo()
    expect([...selected.value].sort()).toEqual([...variants[1]].sort())
    expect([...columnCardIds(wrapper, 'straight')[0]].sort()).toEqual(
      [...selected.value].sort()
    )
    wrapper.unmount()
  })

  it('炸弹最大组：6 张先整组选中，再点牌拆成 5 张/加回', async () => {
    const cards = ['S7#0', 'S7#1', 'H7#0', 'H7#1', 'C7#0', 'C7#1']
    const { wrapper, selected, candidates } = mountHarness(
      { cards, sortMode: 'rank', showHeader: false },
      { candidateIndex: 0 }
    )
    expect(candidates[0].kind).toBe('bomb')
    expect(candidates[0].label).toBe('炸弹 6×7')
    expect(wrapper.find('[data-column-kind="bomb"]')).toBeTruthy()
    expect(wrapper.findAll('[data-column-kind="bomb"] [data-card-id]')).toHaveLength(5)
    expect(wrapper.find('.hand-count').text()).toBe('×6')

    const firstId = String(
      wrapper.find('[data-column-kind="bomb"] [data-card-id]').attributes('data-card-id')
    )
    await wrapper.find('[data-column-kind="bomb"] [data-card-id]').trigger('click')
    await nextTick()
    expect(selected.value).toHaveLength(6)

    await wrapper.find(`[data-card-id="${firstId}"]`).trigger('click')
    await nextTick()
    expect(selected.value).toHaveLength(5)
    expect(selected.value).not.toContain(firstId)

    await wrapper.find(`[data-card-id="${firstId}"]`).trigger('click')
    await nextTick()
    expect(selected.value).toHaveLength(6)
    expect(selected.value).toContain(firstId)
    wrapper.unmount()
  })

  it('5 张炸弹也能在整理态内从 5 张拆到 4 张', async () => {
    const cards = ['S7#0', 'S7#1', 'H7#0', 'H7#1', 'C7#0']
    const { wrapper, selected, candidates } = mountHarness(
      { cards, sortMode: 'rank', showHeader: false },
      { candidateIndex: 0 }
    )
    expect(candidates[0].kind).toBe('bomb')
    expect(candidates[0].label).toBe('炸弹 5×7')
    await wrapper.find('[data-column-kind="bomb"] [data-card-id]').trigger('click')
    await nextTick()
    expect(selected.value).toHaveLength(5)
    await wrapper.find('[data-card-id="C7#0"]').trigger('click')
    await nextTick()
    expect(selected.value).toHaveLength(4)
    expect(selected.value).not.toContain('C7#0')
    wrapper.unmount()
  })

  it('拖拉机最大组：先整组选中，再按对子组拆选', async () => {
    const cards = ['H3#0', 'H3#1', 'H4#0', 'H4#1', 'H5#0', 'H5#1']
    const { wrapper, selected, candidates } = mountHarness(
      { cards, sortMode: 'rank', showHeader: false, trump: TRUMP },
      { family: 'shuangkou', candidateIndex: 0 }
    )
    expect(candidates[0].kind).toBe('tractor')
    expect(candidates[0].label).toBe('拖拉机 ♥3-5')
    expect(candidates[0].units).toHaveLength(3)
    await wrapper.find('[data-column-kind="tractor"] [data-card-id]').trigger('click')
    await nextTick()
    expect([...selected.value].sort()).toEqual([...cards].sort())

    await wrapper.find('[data-card-id="H3#0"]').trigger('click')
    await nextTick()
    expect([...selected.value].sort()).toEqual(['H4#0', 'H4#1', 'H5#0', 'H5#1'])

    await wrapper.find('[data-card-id="H3#0"]').trigger('click')
    await nextTick()
    expect([...selected.value].sort()).toEqual([...cards].sort())
    wrapper.unmount()
  })

  it('固定张数组合列 >5 张时展开仍保持整组语义（连对 6 张）', async () => {
    const cards = ['S3#0', 'S3#1', 'S4#0', 'S4#1', 'S5#0', 'S5#1']
    const { wrapper, selected, candidates } = mountHarness(
      { cards, sortMode: 'rank', showHeader: false },
      { candidateIndex: 0 }
    )
    expect(candidates[0].kind).toBe('consecutive_pairs')
    expect(candidates[0].label).toBe('连对 3-5')
    await wrapper.find('.hand-count').trigger('click')
    await nextTick()
    expect(wrapper.findAll('[data-column-kind="consecutive_pairs"] [data-card-id]')).toHaveLength(6)
    await wrapper.find('[data-column-kind="consecutive_pairs"] [data-card-id]').trigger('click')
    await nextTick()
    expect(selected.value).toHaveLength(6)
    wrapper.unmount()
  })

  it('切换候选：收起展开列、保留已选牌，不发 submit/排序事件', async () => {
    const nines = [
      'S9#0',
      'S9#1',
      'H9#0',
      'H9#1',
      'C9#0',
      'C9#1',
      'D9#0',
      'D9#1'
    ]
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', ...nines]
    const { wrapper, selected, candidate } = mountHarness(
      { cards, sortMode: 'rank', showHeader: false },
      { candidateIndex: buildOrganizeCandidates(cards, 'guandan', null, null).findIndex((item) => item.kind === 'bomb') }
    )
    expect(candidate.value?.kind).toBe('bomb')
    // 点击炸弹列整组选中，并展开 ×8
    await wrapper.find('.hand-count').trigger('click')
    await nextTick()
    expect(wrapper.find('.hand-count').attributes('aria-expanded')).toBe('true')
    await wrapper.find('[data-column-kind="bomb"] [data-card-id]').trigger('click')
    await nextTick()
    expect(selected.value).toHaveLength(8)
    const selectedBefore = [...selected.value]

    const hand = wrapper.findComponent(HandCards)
    const selectionEmits = hand.emitted('update:selected')?.length || 0
    await wrapper.find('button.organize-btn').trigger('click')
    await nextTick()
    expect(wrapper.find('button.organize-btn').text()).toBe('顺子 3-7')
    expect(wrapper.find('.hand-count').attributes('aria-expanded')).toBe('false')
    expect(selected.value).toEqual(selectedBefore)
    expect(hand.emitted('submit')).toBeUndefined()
    expect(hand.emitted('update:sortMode')).toBeUndefined()
    expect(hand.emitted('update:selected')?.length || 0).toBe(selectionEmits)
    expect(hand.props('cards')).toEqual(cards)
    wrapper.unmount()
  })
})
