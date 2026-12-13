<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertTriangle, Loader2, Sparkles } from 'lucide-vue-next'

import ModalShell from './common/ModalShell.vue'
import * as roomsApi from '../api/rooms'
import { useAuthStore } from '../stores/auth'
import { useRulesStore } from '../stores/rules'
import type { RoomInfo, RuleTemplate } from '../types'

/**
 * 创建牌桌（05 §4.3）：族 tab → 模板卡 → 房间参数 → 创建。
 *
 * 提交 `template_id` 与 room-scope 的 `decks` 覆盖，**不提交 config / rule_snapshot**
 * （04 §5.4）；其余规则参数由服务端按模板冻结，避免前端与快照口径漂移。
 */
const props = withDefaults(
  defineProps<{
    open: boolean
    groupCode: string
    defaultFamilyCode?: string
  }>(),
  { defaultFamilyCode: '' }
)

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'created', room: RoomInfo): void
}>()

const auth = useAuthStore()
const rules = useRulesStore()

const familyCode = ref('')
const templateId = ref(0)
const roomName = ref('')
const roomNameEdited = ref(false)
const guestAllow = ref(true)
const spectateAllow = ref(true)
const loadingTemplates = ref(false)
const submitting = ref(false)
const errorMessage = ref('')

const families = computed(() => rules.families)
const templates = computed<RuleTemplate[]>(() =>
  familyCode.value ? rules.templatesOf(props.groupCode, familyCode.value) : []
)
const selectedFamily = computed(() => rules.familyByCode(familyCode.value))
const selectedTemplate = computed(
  () => templates.value.find((item) => item.rec_id === templateId.value) ?? null
)
const deckCount = ref<number>(2)
const deckOptions = computed<number[]>(
  () => selectedFamily.value?.capability?.decks?.allowed ?? []
)
const deckDefault = computed(
  () => selectedFamily.value?.capability?.decks?.default ?? deckOptions.value[0] ?? 2
)
const deckError = computed(() => {
  if (!selectedFamily.value || !deckOptions.value.length) return ''
  return deckOptions.value.includes(deckCount.value) ? '' : '请选择牌的数量'
})
const frozenText = computed(() => {
  if (!selectedTemplate.value) return '尚未选模板'
  const decks = deckOptions.value.length ? ` · ${deckCount.value} 副` : ''
  return `将冻结：${selectedTemplate.value.template_name}${decks}`
})

function shortFamilyName(code: string): string {
  const name = rules.familyByCode(code)?.rule_family_name ?? ''
  return name.replace(/\(.*\)/, '').trim() || name
}

function defaultRoomName(code = familyCode.value): string {
  const type = shortFamilyName(code)
  const date = new Date().toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' })
  return [type, auth.displayName, date].filter(Boolean).join(' · ')
}

const nameError = computed(() => {
  const name = roomName.value.trim()
  if (!name) return '请填写房间名称'
  if (name.length > 64) return '房间名称最多 64 字'
  return ''
})

const templateError = computed(() => {
  if (loadingTemplates.value) return ''
  if (!selectedFamily.value) return '请选择玩法族'
  if (!selectedFamily.value.ready) return '该玩法族尚未就绪，暂时不能开桌'
  if (!templates.value.length) return '该玩法族还没有可用模板'
  if (!selectedTemplate.value) return '请选择一个规则模板'
  return ''
})

const canSubmit = computed(
  () =>
    !nameError.value &&
    !templateError.value &&
    !deckError.value &&
    !submitting.value &&
    Boolean(props.groupCode)
)

async function selectFamily(code: string): Promise<void> {
  const family = rules.familyByCode(code)
  if (!family || !family.ready) return
  const allowed = family.capability.decks?.allowed ?? []
  const preferredDecks = family.capability.decks?.default ?? 2
  deckCount.value = allowed.includes(preferredDecks) ? preferredDecks : (allowed[0] ?? 2)
  familyCode.value = code
  if (!roomNameEdited.value) roomName.value = defaultRoomName(code)
  loadingTemplates.value = true
  try {
    const list = await rules.loadTemplates(props.groupCode, code)
    if (familyCode.value !== code) return
    const kept = list.find((item) => item.rec_id === templateId.value)
    const preferred = kept ?? list.find((item) => item.preset) ?? list[0]
    templateId.value = preferred?.rec_id ?? 0
  } catch (error) {
    errorMessage.value = (error as Error).message
  } finally {
    loadingTemplates.value = false
  }
}

async function bootstrap(): Promise<void> {
  errorMessage.value = ''
  // 默认桌名用「玩法 · 开桌人昵称 · 日期」；选中族后由 selectFamily 补上玩法前缀
  roomNameEdited.value = false
  roomName.value = defaultRoomName('')
  guestAllow.value = true
  spectateAllow.value = true
  templateId.value = 0
  deckCount.value = 2

  try {
    await rules.loadFamilies()
  } catch (error) {
    errorMessage.value = (error as Error).message
    return
  }

  const preferred =
    rules.familyByCode(props.defaultFamilyCode) ?? families.value.find((item) => item.ready)
  if (preferred) await selectFamily(preferred.rule_family_code)
}

watch(
  () => props.open,
  (open) => {
    if (open) void bootstrap()
  },
  { immediate: true }
)

async function submit(): Promise<void> {
  if (!canSubmit.value) return
  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await roomsApi.createRoom({
      group_code: props.groupCode,
      room_name: roomName.value.trim(),
      template_id: templateId.value,
      guest_allow: guestAllow.value,
      spectate_allow: spectateAllow.value,
      decks: deckCount.value
    })
    emit('created', result.room)
  } catch (error) {
    errorMessage.value = (error as Error).message
  } finally {
    submitting.value = false
  }
}

function close(): void {
  if (submitting.value) return
  emit('close')
}
</script>

<template>
  <ModalShell
    :open="open"
    title="创建牌桌"
    subtitle="选玩法族和模板，服务端按模板冻结本桌规则；开桌后改模板不影响这一桌。"
    max-width="max-w-3xl"
    :close-on-backdrop="!submitting"
    @close="close"
  >
    <div class="space-y-4">
      <!-- 族 tab -->
      <div>
        <p class="mb-1.5 text-[10px] tracking-[0.24em] text-gold-400/70">玩法族</p>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="family in families"
            :key="family.rule_family_code"
            type="button"
            class="rounded-lg border px-3 py-1.5 text-[13px] transition"
            :class="
              family.rule_family_code === familyCode
                ? 'border-gold-400/60 bg-gold-400/15 text-gold-300'
                : family.ready
                  ? 'border-cream-100/12 bg-cream-100/[0.04] text-ink-300/85 hover:border-gold-400/35'
                  : 'cursor-not-allowed border-cream-100/8 bg-cream-100/[0.02] text-ink-300/40'
            "
            :disabled="!family.ready || submitting"
            @click="selectFamily(family.rule_family_code)"
          >
            {{ family.rule_family_name }}
            <span v-if="!family.ready" class="ml-1 text-[10px]">未就绪</span>
          </button>
        </div>
        <p v-if="!families.length" class="mt-2 text-[12px] text-ink-300/60">正在读取玩法族…</p>
      </div>

      <!-- 模板卡 -->
      <div>
        <div class="mb-1.5 flex items-center justify-between">
          <p class="text-[10px] tracking-[0.24em] text-gold-400/70">规则模板</p>
          <span v-if="loadingTemplates" class="flex items-center gap-1 text-[11px] text-ink-300/60">
            <Loader2 class="h-3 w-3 animate-spin" />读取中
          </span>
        </div>
        <div class="grid gap-2 sm:grid-cols-2">
          <button
            v-for="template in templates"
            :key="template.rec_id"
            type="button"
            class="relative rounded-xl border px-3 py-2.5 text-left transition"
            :class="
              template.rec_id === templateId
                ? 'border-gold-400/70 bg-gold-400/10 shadow-gold'
                : 'border-cream-100/12 bg-cream-100/[0.03] hover:border-gold-400/35'
            "
            :disabled="submitting"
            @click="templateId = template.rec_id"
          >
            <span class="flex items-start gap-1.5">
              <span class="min-w-0 flex-1 truncate text-[13px] text-cream-100">
                {{ template.template_name }}
              </span>
              <span
                v-if="template.preset"
                class="shrink-0 rounded-md border border-gold-400/60 bg-gold-400/15 px-1 py-0.5 text-[10px] leading-none text-gold-300"
              >
                预置
              </span>
              <Sparkles v-else class="h-3 w-3 shrink-0 text-ink-300/50" />
            </span>
            <span class="mt-1 block line-clamp-2 text-[11px] leading-snug text-ink-300/65">
              {{ template.description || '暂无说明' }}
            </span>
          </button>
          <p v-if="!templates.length && !loadingTemplates" class="text-[12px] text-ink-300/60">
            该玩法族还没有可用模板，先去「规则」页复制一套预置模板。
          </p>
        </div>
      </div>

      <!-- 房间参数 -->
      <div class="space-y-2.5">
        <p class="text-[10px] tracking-[0.24em] text-gold-400/70">房间参数</p>
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">牌的数量</span>
          <select
            v-model.number="deckCount"
            class="field"
            :disabled="submitting || deckOptions.length <= 1"
            :aria-invalid="Boolean(deckError)"
          >
            <option v-for="count in deckOptions" :key="count" :value="count">{{ count }} 副</option>
          </select>
          <span class="mt-1 block text-[10px] text-ink-300/55">
            {{ deckOptions.length > 1 ? `默认 ${deckDefault} 副，可在本桌调整` : `本玩法固定 ${deckDefault} 副` }}
          </span>
          <span v-if="deckError" class="mt-1 block text-[12px] text-vermilion-400">
            {{ deckError }}
          </span>
        </label>
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">房间名称</span>
          <input
            v-model="roomName"
            @input="roomNameEdited = true"
            type="text"
            class="field"
            maxlength="64"
            placeholder="例如：周六下午"
            :disabled="submitting"
            :aria-invalid="Boolean(nameError)"
          />
          <span v-if="nameError" class="mt-1 block text-[12px] text-vermilion-400">
            {{ nameError }}
          </span>
        </label>

        <div class="grid gap-2 sm:grid-cols-2">
          <label
            class="flex items-center justify-between gap-2 rounded-xl border border-cream-100/10 bg-felt-950/35 px-3 py-2"
          >
            <span class="min-w-0">
              <span class="block text-[13px] text-cream-100/90">允许客队凭邀请码入座</span>
              <span class="block text-[10px] text-ink-300/55">非本群成员也能进桌</span>
            </span>
            <input
              v-model="guestAllow"
              type="checkbox"
              class="h-4 w-4 shrink-0 accent-gold-400"
              :disabled="submitting"
            />
          </label>
          <label
            class="flex items-center justify-between gap-2 rounded-xl border border-cream-100/10 bg-felt-950/35 px-3 py-2"
          >
            <span class="min-w-0">
              <span class="block text-[13px] text-cream-100/90">允许观战</span>
              <span class="block text-[10px] text-ink-300/55">每席最多 10 人围观</span>
            </span>
            <input
              v-model="spectateAllow"
              type="checkbox"
              class="h-4 w-4 shrink-0 accent-gold-400"
              :disabled="submitting"
            />
          </label>
        </div>

        <p
          v-if="templateError"
          class="flex items-start gap-1.5 rounded-lg border border-vermilion-500/35 bg-vermilion-500/10 px-2.5 py-2 text-[12px] text-vermilion-400"
        >
          <AlertTriangle class="mt-0.5 h-3.5 w-3.5 shrink-0" />
          {{ templateError }}
        </p>
        <p v-if="errorMessage" class="text-[12px] text-vermilion-400" role="alert">
          {{ errorMessage }}
        </p>
      </div>
    </div>

    <template #footer>
      <div class="flex items-center justify-between gap-2 pb-2">
        <span class="text-[11px] text-ink-300/55">
          {{ frozenText }}
        </span>
        <div class="flex items-center gap-2">
          <button
            type="button"
            class="btn-ghost rounded-xl px-4 py-2 text-sm"
            :disabled="submitting"
            @click="close"
          >
            取消
          </button>
          <button
            type="button"
            class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
            :disabled="!canSubmit"
            @click="submit"
          >
            <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
            创建牌桌
          </button>
        </div>
      </div>
    </template>
  </ModalShell>
</template>
