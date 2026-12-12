<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  BookOpen,
  Check,
  ExternalLink,
  Loader2,
  RotateCcw
} from 'lucide-vue-next'

import TemplateForm from '../components/TemplateForm.vue'
import { useAuthStore } from '../stores/auth'
import { useGroupStore } from '../stores/group'
import { useRulesStore } from '../stores/rules'
import type { RuleSnapshot, RuleTemplate } from '../types'
import { ruleDocLink } from '../utils/ruleDocs'

/**
 * 规则与模板（05 §4.4）。
 *
 * 左栏族 tab + 模板列表，右栏完全由 `capability` 动态渲染；
 * 预置模板只读、琥珀提示，规则说明只链到 07 章节，不内嵌条文。
 */
const auth = useAuthStore()
const group = useGroupStore()
const rules = useRulesStore()

const familyCode = ref('')
const selectedId = ref(0)

const listError = ref('')
const actionError = ref('')
const notice = ref('')

const saving = ref(false)
const copying = ref(false)

const snapshot = ref<RuleSnapshot | null>(null)
const snapshotOpen = ref(false)
const snapshotLoading = ref(false)

const groupCode = computed(() => group.currentGroupCode)
const family = computed(() => rules.familyByCode(familyCode.value))
const templates = computed<RuleTemplate[]>(() =>
  familyCode.value && groupCode.value ? rules.templatesOf(groupCode.value, familyCode.value) : []
)
const selected = computed(
  () => templates.value.find((item) => item.rec_id === selectedId.value) ?? null
)
const loadingTemplates = computed(
  () => rules.loadingKey === `${groupCode.value}|${familyCode.value}`
)
const doc = computed(() => ruleDocLink(familyCode.value || ''))

const canEdit = computed(() => {
  if (!selected.value) return false
  if (selected.value.preset) return false
  return (
    auth.isAdmin ||
    group.canManage ||
    (selected.value.owner_login_id || '') === auth.loginId
  )
})

const CREATOR_TEXT = computed(() => {
  if (!selected.value) return ''
  if (selected.value.preset) return '全局预置'
  return selected.value.owner_login_id || '群模板'
})

async function ensureFamilies(): Promise<void> {
  if (!rules.families.length) await rules.loadFamilies()
  if (!familyCode.value) {
    const preferred = rules.familyByCode(group.currentGroup?.default_rule_family_code || '')
    familyCode.value = preferred?.rule_family_code || rules.families[0]?.rule_family_code || ''
  }
}

async function loadTemplates(): Promise<void> {
  if (!groupCode.value || !familyCode.value) return
  listError.value = ''
  try {
    const list = await rules.loadTemplates(groupCode.value, familyCode.value)
    if (!list.some((item) => item.rec_id === selectedId.value)) {
      selectedId.value = list[0]?.rec_id ?? 0
    }
  } catch (error) {
    listError.value = (error as Error).message
  }
}

async function pickFamily(code: string): Promise<void> {
  if (familyCode.value === code) return
  familyCode.value = code
  selectedId.value = 0
  snapshot.value = null
  snapshotOpen.value = false
  actionError.value = ''
  notice.value = ''
  await loadTemplates()
}

function pickTemplate(template: RuleTemplate): void {
  selectedId.value = template.rec_id
  snapshot.value = null
  snapshotOpen.value = false
  actionError.value = ''
  notice.value = ''
}

async function save(config: Record<string, unknown>): Promise<void> {
  if (!selected.value || !groupCode.value) return
  saving.value = true
  actionError.value = ''
  notice.value = ''
  try {
    await rules.saveTemplate(groupCode.value, selected.value, { config })
    notice.value = '已保存；只影响之后开的桌，已开桌用冻结快照。'
  } catch (error) {
    actionError.value = (error as Error).message
  } finally {
    saving.value = false
  }
}

async function copy(name: string): Promise<void> {
  if (!selected.value || !groupCode.value) return
  copying.value = true
  actionError.value = ''
  notice.value = ''
  try {
    const created = await rules.copyTemplate(groupCode.value, selected.value, name)
    await loadTemplates()
    selectedId.value = created.rec_id
    notice.value = `已复制为群模板「${created.template_name}」，可以改了。`
  } catch (error) {
    actionError.value = (error as Error).message
  } finally {
    copying.value = false
  }
}

async function toggleSnapshot(): Promise<void> {
  if (snapshotOpen.value) {
    snapshotOpen.value = false
    return
  }
  if (!selected.value) return
  snapshotLoading.value = true
  actionError.value = ''
  try {
    snapshot.value = await rules.previewSnapshot(selected.value.rec_id)
    snapshotOpen.value = true
  } catch (error) {
    actionError.value = (error as Error).message
  } finally {
    snapshotLoading.value = false
  }
}

async function boot(): Promise<void> {
  listError.value = ''
  try {
    await ensureFamilies()
  } catch (error) {
    listError.value = (error as Error).message
    return
  }
  await loadTemplates()
}

watch(groupCode, () => {
  selectedId.value = 0
  snapshot.value = null
  snapshotOpen.value = false
  void loadTemplates()
})

onMounted(boot)
</script>

<template>
  <div class="mx-auto w-full max-w-[1400px] px-4 py-5 sm:px-6 sm:py-7">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">RULES &amp; TEMPLATES</p>
        <h1 class="mt-1 text-xl font-semibold text-cream-100 sm:text-2xl">规则与模板</h1>
        <p class="mt-1 text-[13px] text-ink-300/70">
          族能力由服务端声明，表单按它渲染；模板改动只影响之后开的桌。
        </p>
      </div>
      <a
        :href="doc.url"
        target="_blank"
        rel="noopener noreferrer"
        class="btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[12px]"
      >
        <BookOpen class="h-3.5 w-3.5" />
        {{ doc.label }}
        <ExternalLink class="h-3 w-3" />
      </a>
    </header>

    <p
      v-if="listError"
      class="mt-4 rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-400"
      role="alert"
    >
      {{ listError }}
    </p>

    <div class="mt-4 grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
      <!-- 左栏：族 tab + 模板列表 -->
      <aside class="space-y-3">
        <div class="glass rounded-2xl p-3">
          <p class="mb-2 text-[10px] tracking-[0.24em] text-gold-400/70">玩法族</p>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="item in rules.families"
              :key="item.rule_family_code"
              type="button"
              class="rounded-lg border px-2.5 py-1.5 text-[12px] transition"
              :class="
                item.rule_family_code === familyCode
                  ? 'border-gold-400/60 bg-gold-400/15 text-gold-300'
                  : 'border-cream-100/12 bg-cream-100/[0.03] text-ink-300/80 hover:border-gold-400/35'
              "
              @click="pickFamily(item.rule_family_code)"
            >
              {{ item.rule_family_name }}
              <span v-if="!item.ready" class="ml-1 text-[10px] text-amber-400">未就绪</span>
            </button>
          </div>
          <p v-if="!rules.families.length && rules.loadingFamilies" class="mt-2 flex items-center gap-1.5 text-[12px] text-ink-300/60">
            <Loader2 class="h-3 w-3 animate-spin" />读取玩法族
          </p>
        </div>

        <div class="glass rounded-2xl p-3">
          <div class="mb-2 flex items-center justify-between">
            <p class="text-[10px] tracking-[0.24em] text-gold-400/70">模板</p>
            <span class="text-[10px] text-ink-300/50">{{ templates.length }} 套</span>
          </div>

          <div v-if="loadingTemplates && !templates.length" class="space-y-1.5">
            <div v-for="n in 3" :key="n" class="h-12 animate-pulse rounded-lg bg-cream-100/[0.04]" />
          </div>

          <div v-else class="max-h-[52vh] space-y-1.5 overflow-y-auto pr-0.5">
            <button
              v-for="template in templates"
              :key="template.rec_id"
              type="button"
              class="w-full rounded-lg border px-2.5 py-2 text-left transition"
              :class="
                template.rec_id === selectedId
                  ? 'border-gold-400/55 bg-gold-400/10'
                  : 'border-transparent bg-cream-100/[0.03] hover:bg-cream-100/[0.06]'
              "
              @click="pickTemplate(template)"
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
                <Check
                  v-else-if="template.rec_id === selectedId"
                  class="h-3.5 w-3.5 shrink-0 text-gold-300"
                />
              </span>
              <span class="mt-0.5 block truncate text-[10px] text-ink-300/55">
                {{ template.preset ? '全局预置' : template.owner_login_id || '群模板' }}
              </span>
            </button>

            <p v-if="!templates.length" class="px-1 py-6 text-center text-[12px] text-ink-300/60">
              该玩法族还没有模板
            </p>
          </div>

          <div class="divider-gold my-2" />
          <p class="flex items-center gap-1.5 px-2 py-1.5 text-[11px] leading-snug text-ink-300/60">
            <RotateCcw class="h-3 w-3 shrink-0" />
            预置模板在创建牌桌时也可选；要改先复制成群模板。
          </p>
        </div>
      </aside>

      <!-- 右栏：模板详情 -->
      <section class="glass min-w-0 rounded-2xl p-4 sm:p-5">
        <div v-if="selected && family" class="space-y-4">
          <div class="flex flex-wrap items-start gap-2">
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-1.5">
                <h2 class="text-lg font-semibold text-cream-100">{{ selected.template_name }}</h2>
                <span class="badge-family">{{ family?.rule_family_name || selected.rule_family_code }}</span>
                <span v-if="selected.preset" class="badge-trump">预置</span>
              </div>
              <p class="mt-1 text-[12px] leading-relaxed text-ink-300/70">
                {{ selected.description || '暂无说明' }}
              </p>
              <p class="mt-1 text-[10px] text-ink-300/45">
                创建者：{{ CREATOR_TEXT }} · 模板编码 {{ selected.template_code }}
              </p>
            </div>
            <button
              type="button"
              class="btn-ghost shrink-0 rounded-lg px-2.5 py-1.5 text-[11px]"
              :disabled="snapshotLoading"
              @click="toggleSnapshot"
            >
              <Loader2 v-if="snapshotLoading" class="mr-1 inline h-3 w-3 animate-spin" />
              {{ snapshotOpen ? '收起快照' : '预览冻结快照' }}
            </button>
          </div>

          <div
            v-if="family && !family.ready"
            class="rounded-xl border border-amber-400/40 bg-amber-400/10 px-3 py-2 text-[12px] text-amber-400"
          >
            该玩法族引擎尚未就绪：模板可以看，不能用来开桌。
          </div>

          <TemplateForm
            :key="selected.rec_id"
            :family="family"
            :template="selected"
            :group-code="groupCode"
            :can-edit="canEdit"
            :saving="saving"
            :copying="copying"
            @save="save"
            @copy="copy"
          />

          <p v-if="notice" class="rounded-lg border border-jade-400/35 bg-jade-500/10 px-3 py-2 text-[12px] text-jade-400">
            {{ notice }}
          </p>
          <p v-if="actionError" class="rounded-lg border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-400" role="alert">
            {{ actionError }}
          </p>

          <div v-if="snapshotOpen && snapshot" class="rounded-xl border border-gold-400/25 bg-felt-950/50 p-3">
            <p class="text-[11px] text-gold-300">
              冻结快照预览 · v{{ snapshot.snapshotVersion }} · 模板 {{ snapshot.templateID }} ·
              {{ snapshot.frozenAt }}
            </p>
            <pre class="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-all text-[11px] leading-relaxed text-ink-300/80">{{ JSON.stringify(snapshot.params, null, 2) }}</pre>
            <p class="mt-1 text-[10px] text-ink-300/50">
              这里只是服务端按开桌口径产出的参数预览，不写任何表。
            </p>
          </div>
        </div>

        <div v-else class="flex flex-col items-center gap-2 py-16 text-center">
          <span class="flex h-12 w-12 items-center justify-center rounded-xl bg-gold-400/12">
            <BookOpen class="h-6 w-6 text-gold-300" />
          </span>
          <p class="text-[15px] text-cream-100">选择一套模板查看参数</p>
          <p class="max-w-xs text-[12px] text-ink-300/60">
            当前族没有模板时，复制一套预置模板即可开始改。
          </p>
        </div>
      </section>
    </div>
  </div>
</template>
