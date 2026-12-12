<script setup lang="ts">
import { computed } from 'vue'
import { AlertCircle, Send, WifiOff } from 'lucide-vue-next'

import type { LegalAction } from '../../types'

/**
 * 动作条（05 §4.5.4、§6.1）。
 *
 * 按钮文案一律取服务端 `legal.actions[].label`；这里**不做**任何本地合法性推断：
 * - 亮牌动作每个都是独立按钮（服务端已按可亮性枚举）；
 * - 出牌只在「已选牌集合 === 某个 legal 出牌动作的 cards 集合」时才可提交，
 *   这只是集合比对，不是规则判断；
 * - `legal` 为空时只显示「等待其他玩家」，原因提示 `text-[13px]` 常驻。
 */
const props = withDefaults(
  defineProps<{
    legal: LegalAction[]
    selected?: string[]
    connected?: boolean
    interactive?: boolean
    phase?: string
    dealing?: boolean
    isSpectator?: boolean
    /** 服务端错误/断线原因，常驻在按钮上方 */
    reason?: string
    connectionDetail?: string
  }>(),
  {
    selected: () => [],
    connected: true,
    interactive: false,
    phase: '',
    dealing: false,
    isSpectator: false,
    reason: '',
    connectionDetail: ''
  }
)

const emit = defineEmits<{
  (event: 'act', action: LegalAction): void
  (event: 'submit'): void
  (event: 'clear'): void
}>()

function sameSet(left: string[], right: string[]): boolean {
  if (left.length !== right.length) return false
  const a = [...left].sort()
  const b = [...right].sort()
  return a.every((value, index) => value === b[index])
}

const reveals = computed(() => props.legal.filter((item) => item.action === 'reveal'))
const plays = computed(() => props.legal.filter((item) => item.action === 'play'))
const others = computed(() =>
  props.legal.filter((item) => item.action !== 'reveal' && item.action !== 'play')
)

const matched = computed(
  () => plays.value.find((item) => sameSet(item.cards || [], props.selected)) || null
)

const disabled = computed(() => !props.connected || props.dealing)
const canSubmit = computed(() => props.interactive && Boolean(matched.value) && !disabled.value)
const submitLabel = computed(() => matched.value?.label || '出牌')

const reasonLine = computed(() => {
  if (!props.connected) return props.connectionDetail || '连接已断开，正在重连…'
  if (props.isSpectator) return '观战中，不能操作牌局'
  if (props.dealing) return '发牌中…'
  if (props.reason) return props.reason
  if (props.phase === 'settled') return '本局已结算，等待房主开下一局'
  if (!props.legal.length) return '等待其他玩家'
  if (props.phase === 'reveal' && reveals.value.length) {
    return '亮牌阶段：可以亮牌，也可以直接等首引'
  }
  if (props.interactive && plays.value.length) {
    if (!props.selected.length) return '轮到你出牌：点牌选择，再按「出牌」'
    if (!matched.value) return '这组牌不在服务端给出的可出范围，换一张试试'
    return matched.value.label
  }
  return '等待其他玩家'
})

const showPlayButton = computed(
  () => props.interactive || plays.value.length > 0 || props.selected.length > 0
)

function isRevealSelected(item: LegalAction): boolean {
  const card = item.cards?.[0]
  return Boolean(card) && props.selected.includes(card as string)
}
</script>

<template>
  <div class="action-bar action-bar-shell">
    <div class="flex min-w-0 flex-1 flex-col gap-1">
      <p class="action-reason">
        <WifiOff v-if="!connected" class="h-3.5 w-3.5 shrink-0" />
        <AlertCircle v-else-if="reason" class="h-3.5 w-3.5 shrink-0 text-amber-400" />
        <span class="min-w-0">{{ reasonLine }}</span>
      </p>
      <p class="action-hint hidden text-[11px] text-ink-300/45 sm:block">
        ←→ 移动 · Space 选中 · Enter 出牌 · Esc 取消
      </p>
    </div>

    <div class="flex flex-wrap items-center justify-end gap-2">
      <button
        v-for="item in reveals"
        :key="`reveal-${item.mode}-${(item.cards || []).join('-')}`"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px] font-medium"
        :class="isRevealSelected(item) ? 'ring-1 ring-gold-300' : ''"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        {{ item.label }}
      </button>

      <button
        v-for="item in others"
        :key="`other-${item.action}-${item.label}`"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px]"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        {{ item.label }}
      </button>

      <button
        v-if="selected.length"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px]"
        :disabled="disabled"
        @click="emit('clear')"
      >
        取消选择
      </button>

      <button
        v-if="showPlayButton"
        type="button"
        class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-base font-semibold"
        :disabled="!canSubmit"
        :title="matched ? matched.label : '先在服务端给出的可出组合里选牌'"
        @click="emit('submit')"
      >
        <Send class="h-4 w-4" />
        {{ submitLabel }}
      </button>
    </div>
  </div>
</template>
