// @vitest-environment jsdom
/**
 * 整理牌交互（05 §4.5.4，改正 #16）：
 * 在 DOM 中点击整理按钮，校验顺子成交、拖拉机不竖排、展开列收起、选中保留、
 * 排序档/牌 ID/动作均不被改动。按钮接线与 RoomView 一致（父组件切换 organized）。
 */
import { defineComponent, h, nextTick, ref } from 'vue'
import { mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import HandCards from '../HandCards.vue'

function mountHarness(props: Record<string, unknown>) {
  const selected = ref<string[]>([])
  const organized = ref(false)
  const cards = [...(props.cards as string[])]
  const Wrapper = defineComponent({
    setup() {
      return () =>
        h('div', [
          h(
            'button',
            {
              type: 'button',
              class: 'organize-btn',
              'aria-pressed': organized.value ? 'true' : 'false',
              onClick: () => {
                organized.value = !organized.value
              }
            },
            '整理牌'
          ),
          h(HandCards, {
            ...props,
            cards,
            selected: selected.value,
            organized: organized.value,
            'onUpdate:selected': (value: string[]) => {
              selected.value = value
            }
          })
        ])
    }
  })
  const wrapper = mount(Wrapper)
  return { wrapper, cards, selected, organized }
}

function columnKinds(wrapper: VueWrapper): Array<string | undefined> {
  return wrapper
    .findAll('[data-column-kind]')
    .map((column) => column.attributes('data-column-kind'))
}

function columnCardIds(wrapper: VueWrapper, kind: 'normal' | 'straight'): string[][] {
  return wrapper.findAll(`[data-column-kind="${kind}"]`).map((column) =>
    column
      .findAll('[data-card-id]')
      .map((card) => String(card.attributes('data-card-id')))
  )
}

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

describe('HandCards 整理牌交互（改正 #16）', () => {
  it('点击进入整理态：顺子成一列、展开列收起、选中保留、再点回普通竖列', async () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', ...NINES]
    const { wrapper, selected, organized } = mountHarness({
      cards,
      straightOrganize: true,
      sortMode: 'rank',
      showHeader: false
    })
    const hand = wrapper.findComponent(HandCards)
    const organizeButton = wrapper.find('button.organize-btn')
    expect(organizeButton.element.tagName).toBe('BUTTON')
    expect(organizeButton.attributes('aria-pressed')).toBe('false')

    // 普通态：9 一列 ×8 + 3/4/5/6/7 各一列
    expect(columnKinds(wrapper)).toEqual([
      'normal',
      'normal',
      'normal',
      'normal',
      'normal',
      'normal'
    ])
    expect(wrapper.find('.hand-count').text()).toBe('×8')

    // 折叠态点牌 = 选中同 card_key 的全部副本（黑桃9 两张）
    await wrapper.find('[data-card-id="S9#0"]').trigger('click')
    const selectedBefore = [...selected.value]
    expect(selectedBefore).toEqual(['S9#0', 'S9#1'])
    const selectionEmits = hand.emitted('update:selected')?.length || 0

    // 展开 ×8 列，显示全部 13 张
    await wrapper.find('.hand-count').trigger('click')
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(13)

    // 点击整理牌：顺子（7..3）压成同一竖列，9 列在前
    await organizeButton.trigger('click')
    await nextTick()
    expect(organized.value).toBe(true)
    expect(organizeButton.attributes('aria-pressed')).toBe('true')
    expect(columnKinds(wrapper)).toEqual(['normal', 'straight'])
    expect(columnCardIds(wrapper, 'straight')).toEqual([
      ['S7#0', 'D6#0', 'C5#0', 'H4#0', 'S3#0']
    ])
    // 展开列全部收起：9 列回到 5 张可见 + ×8，总牌面 5+5
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(10)
    expect(wrapper.find('.hand-count').attributes('aria-expanded')).toBe('false')
    // 选中保留、未发 submit/排序事件、牌 ID 未改
    expect(selected.value).toEqual(selectedBefore)
    expect(hand.emitted('update:selected')?.length || 0).toBe(selectionEmits)
    expect(hand.emitted('submit')).toBeUndefined()
    expect(hand.emitted('update:sortMode')).toBeUndefined()
    expect(hand.props('cards')).toEqual(cards)

    // 再点回到普通同点数竖列（展开状态保持已收起）
    await organizeButton.trigger('click')
    await nextTick()
    expect(organized.value).toBe(false)
    expect(organizeButton.attributes('aria-pressed')).toBe('false')
    expect(columnKinds(wrapper)).toEqual([
      'normal',
      'normal',
      'normal',
      'normal',
      'normal',
      'normal'
    ])
    expect(wrapper.findAll('[data-column-kind="straight"]')).toHaveLength(0)
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(10)
    expect(selected.value).toEqual(selectedBefore)
    expect(hand.emitted('submit')).toBeUndefined()
    wrapper.unmount()
  })

  it('拖拉机/连对不竖排：三对连续整理后仍是三列同点数竖列', async () => {
    const cards = ['S8#0', 'H8#0', 'S9#0', 'H9#0', 'S10#0', 'H10#0']
    const { wrapper, organized } = mountHarness({
      cards,
      straightOrganize: true,
      sortMode: 'rank',
      showHeader: false
    })
    await wrapper.find('button.organize-btn').trigger('click')
    await nextTick()
    expect(organized.value).toBe(true)
    expect(columnKinds(wrapper)).toEqual(['normal', 'normal', 'normal'])
    expect(wrapper.findAll('[data-column-kind="straight"]')).toHaveLength(0)
    expect(columnCardIds(wrapper, 'normal').map((ids) => ids.length)).toEqual([2, 2, 2])
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(6)
    wrapper.unmount()
  })

  it('没有顺子牌型的族：整理态只收起展开列与重排，不制造顺子列', async () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', ...NINES]
    const { wrapper, organized } = mountHarness({
      cards,
      straightOrganize: false,
      sortMode: 'rank',
      showHeader: false
    })
    await wrapper.find('.hand-count').trigger('click')
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(13)
    await wrapper.find('button.organize-btn').trigger('click')
    await nextTick()
    expect(organized.value).toBe(true)
    expect(columnKinds(wrapper)).toEqual([
      'normal',
      'normal',
      'normal',
      'normal',
      'normal',
      'normal'
    ])
    expect(wrapper.findAll('[data-column-kind="straight"]')).toHaveLength(0)
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(10)
    expect(wrapper.find('.hand-count').attributes('aria-expanded')).toBe('false')
    wrapper.unmount()
  })

  it('连续 7 点只压出恰好 5 张顺子，余下点回普通列；退出整理态恢复', async () => {
    const cards = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', 'H8#0', 'C9#0']
    const { wrapper, organized } = mountHarness({
      cards,
      straightOrganize: true,
      sortMode: 'rank',
      showHeader: false
    })
    await wrapper.find('button.organize-btn').trigger('click')
    await nextTick()
    expect(organized.value).toBe(true)
    expect(columnKinds(wrapper)).toEqual(['normal', 'normal', 'straight'])
    expect(columnCardIds(wrapper, 'straight')).toEqual([
      ['S7#0', 'D6#0', 'C5#0', 'H4#0', 'S3#0']
    ])
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(7)
    expect(wrapper.find('.hand-count').exists()).toBe(false)

    await wrapper.find('button.organize-btn').trigger('click')
    await nextTick()
    expect(organized.value).toBe(false)
    expect(wrapper.findAll('[data-column-kind="straight"]')).toHaveLength(0)
    expect(wrapper.findAll('[data-card-id]')).toHaveLength(7)
    wrapper.unmount()
  })

  it('整理态点顺子列整条选中，重复点同一列循环切换 legal 的不同组合', async () => {
    // 3/4/7 各两张：共 2×2×1×1×2 = 8 条合法组合
    const cards = [
      'H3#0', 'D3#0', 'S4#0', 'H4#0', 'D5#0', 'H6#0', 'S7#0', 'D7#0'
    ]
    const legalCardSets = [
      ['H3#0', 'S4#0', 'D5#0', 'H6#0', 'S7#0'],
      ['D3#0', 'H4#0', 'D5#0', 'H6#0', 'D7#0'],
      ['H3#0', 'H4#0', 'D5#0', 'H6#0', 'S7#0']
    ]
    const { wrapper, selected } = mountHarness({
      cards,
      legalCardSets,
      straightOrganize: true,
      sortMode: 'rank',
      showHeader: false
    })
    await wrapper.find('button.organize-btn').trigger('click')
    await nextTick()
    const straight = wrapper.find('[data-column-kind="straight"]')
    expect(straight.exists()).toBe(true)
    expect(columnCardIds(wrapper, 'straight')[0]).toHaveLength(5)

    // 第一次点：整条选中第一组，列内展示与选中保持同一组合
    await straight.findAll('[data-card-id]')[0].trigger('click')
    expect([...selected.value].sort()).toEqual([...legalCardSets[0]].sort())
    expect([...columnCardIds(wrapper, 'straight')[0]].sort()).toEqual([...selected.value].sort())
    // 重复点同一列：切到第二组，且不会变成同点数整组（不会选到两张 3/4/7）
    await straight.findAll('[data-card-id]')[0].trigger('click')
    expect([...selected.value].sort()).toEqual([...legalCardSets[1]].sort())
    expect(selected.value).toHaveLength(5)
    // 第三组
    await straight.findAll('[data-card-id]')[0].trigger('click')
    expect([...selected.value].sort()).toEqual([...legalCardSets[2]].sort())
    // 循环回第一组
    await straight.findAll('[data-card-id]')[0].trigger('click')
    expect([...selected.value].sort()).toEqual([...legalCardSets[0]].sort())
    wrapper.unmount()
  })
})

describe('折叠态拆对选牌（跟单牌只出一张）', () => {
  it('服务端只给出单张动作时，点击对子列只选一张', async () => {
    const { wrapper, selected } = mountHarness({
      cards: ['H9#0', 'H9#1', 'S3#0'],
      sortMode: 'suit',
      legalCardSets: [['H9#0'], ['H9#1'], ['S3#0']]
    })
    await wrapper.find('[data-card-id="H9#0"]').trigger('click')
    expect(selected.value).toHaveLength(1)
    expect(['H9#0', 'H9#1']).toContain(selected.value[0])
    wrapper.unmount()
  })

  it('服务端给出整组对子动作时，点击对子列仍选两张', async () => {
    const { wrapper, selected } = mountHarness({
      cards: ['H9#0', 'H9#1', 'S3#0'],
      sortMode: 'suit',
      legalCardSets: [['H9#0', 'H9#1']]
    })
    await wrapper.find('[data-card-id="H9#0"]').trigger('click')
    expect([...selected.value].sort()).toEqual(['H9#0', 'H9#1'])
    wrapper.unmount()
  })

  it('未传合法组合时维持整组选中（兼容旧调用）', async () => {
    const { wrapper, selected } = mountHarness({
      cards: ['H9#0', 'H9#1'],
      sortMode: 'suit'
    })
    await wrapper.find('[data-card-id="H9#0"]').trigger('click')
    expect([...selected.value].sort()).toEqual(['H9#0', 'H9#1'])
    wrapper.unmount()
  })
})
