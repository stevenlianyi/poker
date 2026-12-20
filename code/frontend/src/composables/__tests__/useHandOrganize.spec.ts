import { nextTick, ref } from 'vue'
import { describe, expect, it } from 'vitest'

import type { TrumpView, WildView } from '../../types'
import { useHandOrganize } from '../useHandOrganize'

function setup(
  initialHand: string[],
  options: { family?: string; trump?: TrumpView | null; wild?: WildView | null } = {}
) {
  const hand = ref(initialHand)
  const family = ref(options.family || 'guandan')
  const round = ref(1)
  const room = ref('room-1')
  const trump = ref<TrumpView | null>(options.trump || null)
  const wild = ref<WildView | null>(options.wild || null)
  const organize = useHandOrganize({
    hand: () => hand.value,
    family: () => family.value,
    trump: () => trump.value,
    wild: () => wild.value,
    roundKey: () => round.value,
    roomKey: () => room.value
  })
  return { hand, family, round, room, trump, wild, organize }
}

const STRAIGHT_RUN = ['S3#0', 'H4#0', 'C5#0', 'D6#0', 'S7#0', 'H8#0', 'C9#0']

describe('useHandOrganize（05 v0.9 §4.5.4）', () => {
  it('默认关闭；打开从第一条候选开始并循环切换，可清空', () => {
    const { organize } = setup(STRAIGHT_RUN)
    expect(organize.active.value).toBe(false)
    expect(organize.label.value).toBe('整理牌')
    expect(organize.candidates.value).toHaveLength(3)
    expect(organize.title.value).toBe('整理牌：共 3 种组合，按一次开始整理')

    organize.cycle()
    expect(organize.active.value).toBe(true)
    expect(organize.label.value).toBe('顺子 3-7')
    expect(organize.title.value).toBe('整理牌：当前 顺子 3-7（1/3），再按切换下一条')

    organize.cycle()
    expect(organize.label.value).toBe('顺子 4-8')
    organize.cycle()
    expect(organize.label.value).toBe('顺子 5-9')
    organize.cycle()
    expect(organize.label.value).toBe('顺子 3-7')

    organize.clear()
    expect(organize.active.value).toBe(false)
    expect(organize.label.value).toBe('整理牌')
  })

  it('当前候选失效时回退第一条可用；候选清空时自动关闭', async () => {
    const { hand, organize } = setup(STRAIGHT_RUN)
    organize.cycle()
    expect(organize.label.value).toBe('顺子 3-7')

    hand.value = ['S4#0', 'H5#0', 'C6#0', 'D7#0', 'S8#0']
    await nextTick()
    expect(organize.active.value).toBe(true)
    expect(organize.label.value).toBe('顺子 4-8')

    hand.value = ['S3#0', 'H5#0']
    await nextTick()
    expect(organize.active.value).toBe(false)
    expect(organize.label.value).toBe('整理牌')
    expect(organize.title.value).toBe('整理牌：当前手牌没有可整理组合')
  })

  it('同一局手牌变化但当前候选仍存在时保持当前候选', async () => {
    const { hand, organize } = setup(STRAIGHT_RUN)
    organize.cycle()
    organize.cycle()
    expect(organize.label.value).toBe('顺子 4-8')

    // 去掉 3，4-8 仍存在：不重置、不回退，继续停在当前候选
    hand.value = STRAIGHT_RUN.slice(1)
    await nextTick()
    expect(organize.active.value).toBe(true)
    expect(organize.label.value).toBe('顺子 4-8')
  })

  it('没有候选时循环无效果', () => {
    const { organize } = setup(['S3#0', 'H5#0', 'C7#0', 'D9#0'])
    expect(organize.candidates.value).toHaveLength(0)
    organize.cycle()
    expect(organize.active.value).toBe(false)
    expect(organize.label.value).toBe('整理牌')
    expect(organize.title.value).toBe('整理牌：当前手牌没有可整理组合')
  })

  it('新一局/换房/换族回到关闭', async () => {
    const { round, room, family, organize } = setup(STRAIGHT_RUN)
    organize.cycle()
    expect(organize.active.value).toBe(true)

    round.value = 2
    await nextTick()
    expect(organize.active.value).toBe(false)

    organize.cycle()
    room.value = 'room-2'
    await nextTick()
    expect(organize.active.value).toBe(false)

    organize.cycle()
    family.value = 'shuangkou'
    await nextTick()
    expect(organize.active.value).toBe(false)
  })
})
