<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Loader2, Plus, RefreshCw, Users } from 'lucide-vue-next'

import ModalShell from '../components/common/ModalShell.vue'
import { useGroupStore } from '../stores/group'
import { useRulesStore } from '../stores/rules'

/**
 * 好友群（05 §4.2）。
 *
 * 组织单位是「好友群」；成员由群主/管理员添加，不做申请加入。
 */
const router = useRouter()
const group = useGroupStore()
const rules = useRulesStore()

const loadError = ref('')
const enteringCode = ref('')

const createOpen = ref(false)
const createName = ref('')
const createCode = ref('')
const createError = ref('')
const creating = ref(false)

const ROLE_TEXT: Record<string, string> = { OWNER: '群主', ADMIN: '管理员', MEMBER: '成员' }

const nameError = computed(() => {
  const name = createName.value.trim()
  if (!name) return '请填写好友群名称'
  if (name.length > 64) return '名称最多 64 字'
  return ''
})

const codeError = computed(() => {
  const code = createCode.value.trim()
  if (!code) return ''
  return /^[a-z0-9_]{2,32}$/.test(code)
    ? ''
    : '群编码只能用小写字母、数字与下划线，2–32 位'
})

const canCreate = computed(
  () => !nameError.value && !codeError.value && !creating.value
)

function familyName(code: string): string {
  return rules.familyByCode(code)?.rule_family_name || code || '未设置'
}

async function load(): Promise<void> {
  loadError.value = ''
  try {
    await group.loadGroups(true)
  } catch (error) {
    loadError.value = (error as Error).message
  }
  if (!rules.families.length) void rules.loadFamilies().catch(() => undefined)
}

async function enter(code: string): Promise<void> {
  if (enteringCode.value) return
  enteringCode.value = code
  try {
    await group.switchTo(code)
    await router.push({ name: 'lobby' })
  } finally {
    enteringCode.value = ''
  }
}

function openCreate(): void {
  createOpen.value = true
  createName.value = ''
  createCode.value = ''
  createError.value = ''
}

async function submitCreate(): Promise<void> {
  if (!canCreate.value) return
  creating.value = true
  createError.value = ''
  try {
    const created = await group.create(createName.value.trim(), createCode.value.trim())
    createOpen.value = false
    await enter(created.group_code)
  } catch (error) {
    createError.value = (error as Error).message
  } finally {
    creating.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6 sm:py-8">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">FRIENDS GROUP</p>
        <h1 class="mt-1 text-2xl font-semibold text-cream-100">我的好友群</h1>
        <p class="mt-1 text-[13px] text-ink-300/70">
          选一个群进大厅；跨群客队凭 6 位邀请码进桌，不进群成员列表。
        </p>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          class="btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
          :disabled="group.loading"
          @click="load"
        >
          <RefreshCw class="h-3.5 w-3.5" :class="group.loading ? 'animate-spin' : ''" />
          刷新
        </button>
        <button
          type="button"
          class="btn-gold flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-medium"
          @click="openCreate"
        >
          <Plus class="h-4 w-4" />
          创建好友群
        </button>
      </div>
    </header>

    <p
      v-if="loadError"
      class="mt-4 rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[13px] text-vermilion-400"
      role="alert"
    >
      {{ loadError }}
    </p>

    <!-- 空状态（05 §4.2） -->
    <div
      v-if="!group.loading && !group.groups.length"
      class="felt-panel mt-6 flex flex-col items-center gap-3 rounded-2xl px-6 py-14 text-center shadow-table"
    >
      <span class="flex h-14 w-14 items-center justify-center rounded-2xl bg-gold-400/12">
        <Users class="h-7 w-7 text-gold-300" />
      </span>
      <h2 class="text-lg font-semibold text-cream-100">先建一个好友群，再拉朋友开桌</h2>
      <p class="max-w-sm text-[13px] leading-relaxed text-ink-300/70">
        群主按手机号添加成员；建好后把群里的朋友拉进来，就能开牌桌了。
      </p>
      <button
        type="button"
        class="btn-gold mt-1 flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
        @click="openCreate"
      >
        <Plus class="h-4 w-4" />
        创建好友群
      </button>
    </div>

    <!-- 群卡片网格 -->
    <div v-else class="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      <article
        v-for="item in group.groups"
        :key="item.group_code"
        class="glass flex flex-col gap-3 rounded-2xl p-4 transition hover:border-gold-400/35"
        :class="item.group_code === group.currentGroupCode ? 'border-gold-400/40' : ''"
      >
        <div class="flex items-start gap-2">
          <span
            class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-group/25 text-base font-semibold text-cream-100"
          >
            {{ (item.group_name || '群').slice(0, 1) }}
          </span>
          <div class="min-w-0 flex-1">
            <h2 class="truncate text-[15px] font-semibold text-cream-100">{{ item.group_name }}</h2>
            <p class="mt-0.5 truncate text-[11px] text-ink-300/55">{{ item.group_code }}</p>
          </div>
          <span
            class="shrink-0 rounded-full border px-2 py-0.5 text-[10px]"
            :class="
              item.my_role === 'OWNER'
                ? 'border-gold-400/60 bg-gold-400/15 text-gold-300'
                : item.my_role === 'ADMIN'
                  ? 'border-group/50 bg-group/15 text-cream-100'
                  : 'border-cream-100/15 bg-cream-100/5 text-ink-300/80'
            "
          >
            {{ ROLE_TEXT[item.my_role] || item.my_role }}
          </span>
        </div>

        <dl class="grid grid-cols-2 gap-2 text-[11px]">
          <div class="rounded-lg bg-felt-950/35 px-2 py-1.5">
            <dt class="text-ink-300/50">成员</dt>
            <dd class="mt-0.5 font-num text-[15px] text-cream-100">{{ item.member_count }}</dd>
          </div>
          <div class="rounded-lg bg-felt-950/35 px-2 py-1.5">
            <dt class="text-ink-300/50">默认玩法族</dt>
            <dd class="mt-0.5 truncate text-[12px] text-cream-100">
              {{ familyName(item.default_rule_family_code) }}
            </dd>
          </div>
          <div class="col-span-2 rounded-lg bg-felt-950/35 px-2 py-1.5">
            <dt class="text-ink-300/50">默认皮肤</dt>
            <dd class="mt-0.5 truncate text-[12px] text-cream-100">
              {{ item.default_skin_code || '未设置' }}
            </dd>
          </div>
        </dl>

        <button
          type="button"
          class="btn-ghost mt-auto flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
          :disabled="enteringCode === item.group_code"
          @click="enter(item.group_code)"
        >
          <Loader2
            v-if="enteringCode === item.group_code"
            class="h-3.5 w-3.5 animate-spin"
          />
          <template v-else>
            {{ item.group_code === group.currentGroupCode ? '进入大厅' : '切换并进入' }}
            <ArrowRight class="h-3.5 w-3.5" />
          </template>
        </button>
      </article>

      <!-- 创建卡 -->
      <button
        type="button"
        class="flex min-h-[168px] flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-gold-400/30 bg-gold-400/[0.04] p-4 text-center transition hover:border-gold-400/60 hover:bg-gold-400/[0.08]"
        @click="openCreate"
      >
        <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-gold-400/15">
          <Plus class="h-5 w-5 text-gold-300" />
        </span>
        <span class="text-[13px] text-cream-100">创建好友群</span>
        <span class="text-[11px] text-ink-300/55">名称 + 编码（可自动生成）</span>
      </button>
    </div>

    <ModalShell
      :open="createOpen"
      title="创建好友群"
      subtitle="创建者自动成为群主；成员由群主/管理员按手机号添加，不做申请加入。"
      max-width="max-w-md"
      :close-on-backdrop="!creating"
      @close="createOpen = false"
    >
      <div class="space-y-3">
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">好友群名称</span>
          <input
            v-model="createName"
            type="text"
            maxlength="64"
            class="field"
            placeholder="例如：周末牌局"
            :disabled="creating"
          />
          <span v-if="nameError" class="mt-1 block text-[12px] text-vermilion-400">
            {{ nameError }}
          </span>
        </label>

        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">群编码（可选）</span>
          <input
            v-model.trim="createCode"
            type="text"
            maxlength="32"
            class="field font-num tracking-[0.08em]"
            placeholder="留空由服务端生成"
            :disabled="creating"
          />
          <span v-if="codeError" class="mt-1 block text-[12px] text-vermilion-400">
            {{ codeError }}
          </span>
          <span v-else class="mt-1 block text-[11px] text-ink-300/50">
            小写字母、数字与下划线，2–32 位
          </span>
        </label>

        <p v-if="createError" class="text-[12px] text-vermilion-400" role="alert">
          {{ createError }}
        </p>
      </div>

      <template #footer>
        <div class="flex items-center justify-end gap-2 pb-2">
          <button
            type="button"
            class="btn-ghost rounded-xl px-4 py-2 text-sm"
            :disabled="creating"
            @click="createOpen = false"
          >
            取消
          </button>
          <button
            type="button"
            class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
            :disabled="!canCreate"
            @click="submitCreate"
          >
            <Loader2 v-if="creating" class="h-4 w-4 animate-spin" />
            创建并进入
          </button>
        </div>
      </template>
    </ModalShell>
  </div>
</template>
