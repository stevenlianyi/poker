<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertTriangle, Copy, Loader2, Save } from 'lucide-vue-next'

import type { RuleFamily, RuleParam, RuleTemplate } from '../types'

/**
 * 模板表单（05 §4.4、03 §3.1）。
 *
 * - 字段完全由 `capability.params` 生成，族不支持的开关不渲染；
 * - 预置模板整表单 disabled + 琥珀提示，只能「复制为群模板」；
 * - 只在表单层做类型/值域提示（键名与 allowed 来自服务端），不推断任何牌型或大小。
 */
const props = defineProps<{
  family: RuleFamily
  template: RuleTemplate
  groupCode: string
  canEdit: boolean
  saving?: boolean
  copying?: boolean
}>()

const emit = defineEmits<{
  (event: 'save', config: Record<string, unknown>): void
  (event: 'copy', name: string): void
}>()

const draft = ref<Record<string, unknown>>({})

const params = computed<RuleParam[]>(() => props.family.capability?.params ?? [])
const locked = computed(() => props.template.preset || !props.canEdit)

function buildDraft(): void {
  const next: Record<string, unknown> = {}
  for (const param of params.value) {
    const value = props.template.config?.[param.key]
    next[param.key] = value === undefined ? param.default : value
  }
  draft.value = next
}

watch(() => [props.template.rec_id, props.family.rule_family_code], buildDraft, { immediate: true })

function asNumber(value: unknown): number {
  return typeof value === 'number' ? value : Number(value ?? 0)
}

function asBool(value: unknown): boolean {
  return value === true
}

function asString(value: unknown): string {
  return value === undefined || value === null ? '' : String(value)
}

function update(key: string, value: unknown): void {
  draft.value = { ...draft.value, [key]: value }
}

function timeoutOf(): { enabled: boolean; seconds: number } {
  const raw = draft.value.turn_timeout
  const value = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {}
  return { enabled: value.enabled === true, seconds: asNumber(value.seconds) || 0 }
}

function updateTimeout(patch: Partial<{ enabled: boolean; seconds: number }>): void {
  update('turn_timeout', { ...timeoutOf(), ...patch })
}

const errors = computed<Record<string, string>>(() => {
  const result: Record<string, string> = {}

  for (const param of params.value) {
    const value = draft.value[param.key]
    const label = param.label || param.key

    if (param.type === 'int') {
      const number = Number(value)
      if (!Number.isFinite(number)) {
        result[param.key] = `「${label}」请填写数字`
        continue
      }
      if (param.allowed?.length) {
        const allowed = param.allowed.map(Number)
        if (!allowed.includes(number)) {
          result[param.key] = `「${label}」只支持 ${allowed.join(' / ')}`
          continue
        }
      }
      if (
        (param.min !== undefined && number < param.min) ||
        (param.max !== undefined && number > param.max)
      ) {
        result[param.key] = `「${label}」取值需在 ${param.min ?? '-∞'}–${param.max ?? '∞'} 之间`
        continue
      }
    }

    if (param.type === 'bool' && typeof value !== 'boolean') {
      result[param.key] = `「${label}」取值不合法`
    }

    if (param.type === 'string' && param.allowed?.length) {
      if (!param.allowed.map(String).includes(asString(value))) {
        result[param.key] = `「${label}」取值不合法`
      }
    }

    if (param.type === 'object' && param.key === 'turn_timeout') {
      const timeout = timeoutOf()
      if (timeout.enabled && (timeout.seconds < 10 || timeout.seconds > 120)) {
        result[param.key] = '出牌限时必须在 10–120 秒之间'
      }
    }
  }

  return result
})

const hasError = computed(() => Object.keys(errors.value).length > 0)
const disabled = computed(() => locked.value || Boolean(props.saving) || Boolean(props.copying))

function submit(): void {
  if (disabled.value) return
  if (hasError.value) return
  emit('save', { ...draft.value })
}

function copy(): void {
  if (!props.template.preset && props.canEdit) return
  const name = `${props.template.template_name} 副本`.slice(0, 64)
  emit('copy', name)
}

function errorOf(key: string): string {
  return errors.value[key] || ''
}
</script>

<template>
  <div class="space-y-4">
    <div v-if="template.preset" class="rounded-xl border border-amber-400/40 bg-amber-400/10 px-3 py-2.5">
      <p class="flex items-start gap-1.5 text-[12px] leading-relaxed text-amber-400">
        <AlertTriangle class="mt-0.5 h-3.5 w-3.5 shrink-0" />
        <span>预置模板只读，复制后可改。修改只影响之后开的桌，已开桌用冻结快照。</span>
      </p>
    </div>
    <div
      v-else-if="!canEdit"
      class="rounded-xl border border-cream-100/12 bg-cream-100/[0.04] px-3 py-2.5"
    >
      <p class="text-[12px] leading-relaxed text-ink-300/75">
        只有模板创建者或群主/管理员可改；修改只影响之后开的桌，已开桌用冻结快照。
      </p>
    </div>

    <div class="space-y-3">
      <div
        v-for="param in params"
        :key="param.key"
        class="rounded-xl border border-cream-100/10 bg-felt-950/35 px-3 py-2.5"
      >
        <div class="flex items-start gap-3">
          <div class="min-w-0 flex-1">
            <p class="text-[13px] text-cream-100/90">{{ param.label || param.key }}</p>
            <p class="mt-0.5 text-[10px] tracking-[0.12em] text-ink-300/45">{{ param.key }}</p>
          </div>

          <!-- 布尔开关：只渲染 capability.params 里声明的项 -->
          <label v-if="param.type === 'bool'" class="relative inline-flex shrink-0 items-center">
            <input
              type="checkbox"
              class="peer sr-only"
              :checked="asBool(draft[param.key])"
              :disabled="disabled"
              :aria-label="param.label || param.key"
              @change="update(param.key, ($event.target as HTMLInputElement).checked)"
            />
            <span
              class="h-6 w-11 rounded-full border border-cream-100/20 bg-felt-950/70 transition peer-checked:border-gold-400/60 peer-checked:bg-gold-400/70 peer-disabled:opacity-40"
            />
            <span
              class="pointer-events-none absolute left-0.5 h-5 w-5 rounded-full bg-cream-100 shadow transition peer-checked:translate-x-5"
            />
          </label>

          <!-- 枚举整数 -->
          <select
            v-else-if="param.type === 'int' && param.allowed?.length"
            class="field w-28 shrink-0 py-1.5 text-[13px]"
            :value="asNumber(draft[param.key])"
            :disabled="disabled"
            :aria-label="param.label || param.key"
            @change="update(param.key, Number(($event.target as HTMLSelectElement).value))"
          >
            <option v-for="option in param.allowed" :key="String(option)" :value="Number(option)">
              {{ option }}
            </option>
          </select>

          <!-- 区间整数 -->
          <input
            v-else-if="param.type === 'int'"
            type="number"
            inputmode="numeric"
            class="field w-24 shrink-0 py-1.5 text-center font-num text-[15px]"
            :min="param.min"
            :max="param.max"
            :value="asNumber(draft[param.key])"
            :disabled="disabled"
            :aria-label="param.label || param.key"
            @input="update(param.key, Number(($event.target as HTMLInputElement).value))"
          />

          <!-- 枚举字符串 -->
          <select
            v-else-if="param.type === 'string' && param.allowed?.length"
            class="field w-32 shrink-0 py-1.5 text-[13px]"
            :value="asString(draft[param.key])"
            :disabled="disabled"
            :aria-label="param.label || param.key"
            @change="update(param.key, ($event.target as HTMLSelectElement).value)"
          >
            <option v-for="option in param.allowed" :key="String(option)" :value="String(option)">
              {{ option }}
            </option>
          </select>

          <span v-else-if="param.type === 'object'" class="shrink-0 text-[12px] text-ink-300/70">
            {{ timeoutOf().enabled ? `开启 · ${timeoutOf().seconds} 秒` : '关闭' }}
          </span>
          <span v-else class="shrink-0 text-[12px] text-ink-300/60">
            {{ asString(draft[param.key]) || '—' }}
          </span>
        </div>

        <!-- 出牌限时（对象参数，唯一允许嵌套的键，03 §3.1） -->
        <div
          v-if="param.type === 'object' && param.key === 'turn_timeout'"
          class="mt-2 flex flex-wrap items-center gap-2 border-t border-cream-100/8 pt-2"
        >
          <label class="relative inline-flex shrink-0 items-center">
            <input
              type="checkbox"
              class="peer sr-only"
              :checked="timeoutOf().enabled"
              :disabled="disabled"
              aria-label="启用出牌限时"
              @change="updateTimeout({ enabled: ($event.target as HTMLInputElement).checked })"
            />
            <span
              class="h-5 w-9 rounded-full border border-cream-100/20 bg-felt-950/70 transition peer-checked:border-gold-400/60 peer-checked:bg-gold-400/70 peer-disabled:opacity-40"
            />
            <span
              class="pointer-events-none absolute left-0.5 h-4 w-4 rounded-full bg-cream-100 shadow transition peer-checked:translate-x-4"
            />
          </label>
          <span class="text-[11px] text-ink-300/70">开启后 10–120 秒</span>
          <input
            type="number"
            inputmode="numeric"
            class="field w-20 py-1 text-center font-num text-[13px]"
            min="10"
            max="120"
            step="5"
            :value="timeoutOf().seconds"
            :disabled="disabled || !timeoutOf().enabled"
            aria-label="出牌限时秒数"
            @input="updateTimeout({ seconds: Number(($event.target as HTMLInputElement).value) })"
          />
          <span class="text-[11px] text-ink-300/60">秒</span>
          <p class="w-full text-[11px] leading-snug text-ink-300/55">
            超时按最小合法动作自动提交，不判逃跑；默认关闭时不显示倒计时。
          </p>
        </div>

        <p v-if="errorOf(param.key)" class="mt-1.5 text-[12px] text-vermilion-400">
          {{ errorOf(param.key) }}
        </p>
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <button
        type="button"
        class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
        :disabled="disabled || hasError"
        @click="submit"
      >
        <Loader2 v-if="saving" class="h-4 w-4 animate-spin" />
        <Save v-else class="h-4 w-4" />
        {{ saving ? '保存中…' : '保存模板' }}
      </button>

      <button
        v-if="template.preset || !canEdit"
        type="button"
        class="btn-ghost flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm"
        :disabled="disabled"
        @click="copy"
      >
        <Loader2 v-if="copying" class="h-4 w-4 animate-spin" />
        <Copy v-else class="h-4 w-4" />
        {{ copying ? '复制中…' : '复制为群模板' }}
      </button>

      <span v-if="hasError" class="text-[12px] text-vermilion-400">请先修正上面标红的参数</span>
      <span v-else-if="!locked" class="text-[12px] text-jade-400">参数已就绪</span>
    </div>
  </div>
</template>
