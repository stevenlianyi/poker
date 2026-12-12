<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'

/**
 * 6 位数字邀请码输入（05 §4.3）。
 *
 * - 只接受数字：输入与粘贴都会过滤非数字字符；
 * - 每位一格，输入自动前进、退格自动回退；
 * - 填满立即 `complete`，由父组件发起查询（不在组件里判业务）；
 * - 错误提示渲染在格子下方（05 §4.3 / 验收清单）。
 */
const props = withDefaults(
  defineProps<{
    modelValue?: string
    length?: number
    invalid?: boolean
    disabled?: boolean
    error?: string
    label?: string
    autofocus?: boolean
  }>(),
  {
    modelValue: '',
    length: 6,
    invalid: false,
    disabled: false,
    error: '',
    label: '邀请码',
    autofocus: false
  }
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: string): void
  (event: 'complete', value: string): void
}>()

const slots = ref<HTMLInputElement[]>([])
const digits = ref<string[]>(Array.from({ length: props.length }, () => ''))

const code = computed(() => digits.value.join(''))
const full = computed(() => code.value.length === props.length && /^\d+$/.test(code.value))

watch(
  () => props.modelValue,
  (value) => {
    const next = (value || '').replace(/\D/g, '').slice(0, props.length)
    if (next === code.value) return
    digits.value = Array.from({ length: props.length }, (_, index) => next[index] ?? '')
  },
  { immediate: true }
)

watch(
  () => props.length,
  (value) => {
    digits.value = Array.from({ length: value }, (_, index) => digits.value[index] ?? '')
  }
)

function sync(index: number): void {
  emit('update:modelValue', code.value)
  if (full.value) emit('complete', code.value)
  void nextTick(() => slots.value[index]?.focus())
}

function focusSlot(index: number): void {
  const clamped = Math.min(Math.max(index, 0), props.length - 1)
  slots.value[clamped]?.focus()
  slots.value[clamped]?.select()
}

function setDigit(index: number, char: string): void {
  digits.value[index] = char
  sync(index)
}

function onInput(index: number, event: Event): void {
  const input = event.target as HTMLInputElement
  const digitsOnly = input.value.replace(/\D/g, '')
  if (!digitsOnly) {
    input.value = digits.value[index] ?? ''
    return
  }
  // 一次输入多个字符（部分输入法/扫码）时顺序铺开
  const chars = digitsOnly.split('')
  let cursor = index
  for (const char of chars) {
    if (cursor >= props.length) break
    digits.value[cursor] = char
    cursor += 1
  }
  input.value = digits.value[index] ?? ''
  sync(Math.min(cursor, props.length - 1))
}

function onPaste(index: number, event: ClipboardEvent): void {
  event.preventDefault()
  const text = event.clipboardData?.getData('text') ?? ''
  const digitsOnly = text.replace(/\D/g, '')
  if (!digitsOnly) return
  let cursor = index
  for (const char of digitsOnly.split('')) {
    if (cursor >= props.length) break
    digits.value[cursor] = char
    cursor += 1
  }
  sync(Math.min(cursor, props.length - 1))
}

function onKeydown(index: number, event: KeyboardEvent): void {
  if (event.key === 'Backspace') {
    if (digits.value[index]) {
      digits.value[index] = ''
      emit('update:modelValue', code.value)
      return
    }
    if (index > 0) {
      event.preventDefault()
      digits.value[index - 1] = ''
      emit('update:modelValue', code.value)
      focusSlot(index - 1)
    }
    return
  }

  if (event.key === 'ArrowLeft' && index > 0) {
    event.preventDefault()
    focusSlot(index - 1)
    return
  }
  if (event.key === 'ArrowRight' && index < props.length - 1) {
    event.preventDefault()
    focusSlot(index + 1)
    return
  }
  if (event.key === 'Enter' && full.value) {
    event.preventDefault()
    emit('complete', code.value)
  }
}

onMounted(() => {
  if (props.autofocus) focusSlot(0)
})

defineExpose({ focus: () => focusSlot(0) })
</script>

<template>
  <div class="w-full">
    <div
      class="flex items-center justify-center gap-1.5 sm:gap-2"
      role="group"
      :aria-label="label"
    >
      <input
        v-for="(_, index) in digits"
        :key="index"
        :ref="(el) => { if (el) slots[index] = el as unknown as HTMLInputElement }"
        :value="digits[index]"
        type="text"
        inputmode="numeric"
        pattern="[0-9]*"
        autocomplete="off"
        maxlength="6"
        :disabled="disabled"
        :aria-label="`${label}第 ${index + 1} 位`"
        class="field h-[56px] w-full min-w-0 px-0 text-center font-num text-[clamp(20px,6vw,28px)] tabular-nums caret-transparent"
        :class="invalid ? 'border-vermilion-500/80 bg-vermilion-500/10' : ''"
        @input="onInput(index, $event)"
        @paste="onPaste(index, $event)"
        @keydown="onKeydown(index, $event)"
        @focus="($event.target as HTMLInputElement).select()"
      />
    </div>
    <p v-if="error" class="mt-2 text-center text-[13px] text-vermilion-400" role="alert">
      {{ error }}
    </p>
  </div>
</template>
