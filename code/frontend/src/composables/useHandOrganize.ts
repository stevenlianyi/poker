/**
 * 整理牌状态机（05 v0.9 §4.5.4，改正 #21）。
 *
 * - 默认关闭；打开从第一条候选开始；按钮单击在候选间循环；
 * - 局内保持当前候选；候选失效回退第一条可用；新一局/换房/换族回到关闭；
 * - 候选只按手牌结构生成，不判断合法性、不发 WS；排序档持久化不在此处理。
 */
import { computed, ref, watch } from 'vue'

import type { TrumpView, WildView } from '../types'
import { buildOrganizeCandidates } from '../utils/handCombos'

export interface HandOrganizeOptions {
  hand: () => string[]
  family: () => string
  trump: () => TrumpView | null | undefined
  wild: () => WildView | null | undefined
  roundKey: () => string | number
  roomKey: () => string
}

export function useHandOrganize(options: HandOrganizeOptions) {
  const candidates = computed(() =>
    buildOrganizeCandidates(
      options.hand(),
      options.family(),
      options.trump(),
      options.wild()
    )
  )
  const key = ref<string | null>(null)
  const candidate = computed(
    () => candidates.value.find((item) => item.key === key.value) || null
  )
  const active = computed(() => Boolean(candidate.value))
  const index = computed(() =>
    candidates.value.findIndex((item) => item.key === key.value)
  )
  const label = computed(() => candidate.value?.label || '整理牌')
  const title = computed(() => {
    if (!candidates.value.length) return '整理牌：当前手牌没有可整理组合'
    if (!candidate.value) {
      return `整理牌：共 ${candidates.value.length} 种组合，按一次开始整理`
    }
    return `整理牌：当前 ${candidate.value.label}（${index.value + 1}/${candidates.value.length}），再按切换下一条`
  })

  function cycle(): void {
    if (!candidates.value.length) return
    if (key.value === null) {
      key.value = candidates.value[0].key
      return
    }
    const current = candidates.value.findIndex((item) => item.key === key.value)
    const next = current < 0 ? 0 : (current + 1) % candidates.value.length
    key.value = candidates.value[next]?.key ?? null
  }

  function clear(): void {
    key.value = null
  }

  watch(
    () => JSON.stringify(candidates.value.map((item) => item.key)),
    () => {
      if (key.value === null) return
      if (candidates.value.some((item) => item.key === key.value)) return
      key.value = candidates.value[0]?.key ?? null
    }
  )

  watch(
    () => `${options.roomKey()}|${options.roundKey()}|${options.family()}`,
    () => {
      key.value = null
    }
  )

  return { candidates, candidate, active, index, label, title, cycle, clear, key }
}
