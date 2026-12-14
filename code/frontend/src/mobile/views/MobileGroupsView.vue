<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Loader2, LogOut, Plus, RefreshCw, Users } from 'lucide-vue-next'

import { useAuthStore } from '../../stores/auth'
import { useGroupStore } from '../../stores/group'
import type { GroupInfo } from '../../types'
import DesktopOnlySheet from '../components/DesktopOnlySheet.vue'
import MobileSheet from '../components/MobileSheet.vue'

/**
 * 手机版好友群（05 §4.2 / §4.9）：只做「看群、切群、进群」。
 *
 * 建群、成员管理、默认玩法/皮肤都在电脑上做 —— 手机端给 DesktopOnlySheet 提示，
 * 不出现半成品页面（硬约束）。
 */
const router = useRouter()
const auth = useAuthStore()
const group = useGroupStore()

const ROLE_TEXT: Record<string, string> = { OWNER: '群主', ADMIN: '管理员', MEMBER: '成员' }
const FAMILY_TEXT: Record<string, string> = {
  shuangkou: '升级(双扣)',
  gongzhu: '拱猪',
  guandan: '掼蛋'
}

const switching = ref('')
const errorMessage = ref('')
const createOpen = ref(false)
const desktopOpen = ref(false)

const newName = ref('')
const newCode = ref('')
const creating = ref(false)
const createError = ref('')

const groups = computed(() => group.groups)
const canCreate = computed(() => newName.value.trim().length >= 2 && newName.value.trim().length <= 20)

function roleText(role: string): string {
  return ROLE_TEXT[role] || '成员'
}

function familyText(code: string): string {
  return FAMILY_TEXT[code] || code || '未设默认'
}

async function refresh(): Promise<void> {
  errorMessage.value = ''
  try {
    await group.loadGroups(true)
  } catch (error) {
    errorMessage.value = (error as Error).message
  }
}

async function enter(item: GroupInfo): Promise<void> {
  if (switching.value) return
  switching.value = item.group_code
  try {
    await group.switchTo(item.group_code)
    void router.push({ name: 'lobby' })
  } finally {
    switching.value = ''
  }
}

function openCreate(): void {
  newName.value = ''
  newCode.value = ''
  createError.value = ''
  createOpen.value = true
}

async function submitCreate(): Promise<void> {
  if (!canCreate.value || creating.value) return
  createError.value = ''
  creating.value = true
  try {
    await group.create(newName.value.trim(), newCode.value.trim())
    createOpen.value = false
    void router.push({ name: 'lobby' })
  } catch (error) {
    createError.value = (error as Error).message
  } finally {
    creating.value = false
  }
}

async function logout(): Promise<void> {
  await auth.logout()
  void router.replace({ name: 'login' })
}

onMounted(() => {
  void refresh()
})
</script>

<template>
  <div class="m-tabbar-hold m-safe-t min-h-full px-4 pb-4 pt-4">
    <header class="flex items-center justify-between gap-2">
      <div class="min-w-0">
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">GROUPS</p>
        <h1 class="mt-1 truncate text-xl font-semibold text-cream-100">好友群</h1>
      </div>
      <button
        type="button"
        class="m-press btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[12px]"
        :disabled="group.loading"
        @click="refresh"
      >
        <RefreshCw class="h-3.5 w-3.5" :class="group.loading ? 'animate-spin' : ''" />
        刷新
      </button>
    </header>

    <p
      v-if="errorMessage"
      class="mt-3 rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-400"
      role="alert"
    >
      {{ errorMessage }}
    </p>

    <div v-if="group.loading && !groups.length" class="mt-4 space-y-2">
      <div v-for="n in 3" :key="n" class="h-20 animate-pulse rounded-2xl bg-cream-100/[0.04]" />
    </div>

    <div v-else-if="groups.length" class="mt-4 space-y-2">
      <button
        v-for="item in groups"
        :key="item.group_code"
        type="button"
        class="m-card m-press flex w-full items-center gap-3 px-3.5 py-3 text-left"
        :class="item.group_code === group.currentGroupCode ? 'border-gold-400/50' : ''"
        :disabled="Boolean(switching)"
        @click="enter(item)"
      >
        <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gold-400/12">
          <Users class="h-5 w-5 text-gold-300" />
        </span>
        <span class="min-w-0 flex-1">
          <span class="flex items-center gap-1.5">
            <span class="truncate text-[14px] font-medium text-cream-100">{{ item.group_name }}</span>
            <span
              class="shrink-0 rounded-full border px-1.5 py-0.5 text-[10px]"
              :class="
                item.my_role === 'MEMBER'
                  ? 'border-cream-100/15 text-ink-300/70'
                  : 'border-gold-400/50 bg-gold-400/12 text-gold-200'
              "
            >
              {{ roleText(item.my_role) }}
            </span>
          </span>
          <span class="mt-1 flex items-center gap-2 text-[11px] text-ink-300/60">
            <span>{{ item.member_count }} 人</span>
            <span>默认 {{ familyText(item.default_rule_family_code) }}</span>
          </span>
        </span>
        <span class="shrink-0 text-right">
          <span
            v-if="item.group_code === group.currentGroupCode"
            class="block text-[10px] text-gold-300"
          >
            当前
          </span>
          <Loader2 v-if="switching === item.group_code" class="h-4 w-4 animate-spin text-gold-300" />
          <ArrowRight v-else class="h-4 w-4 text-ink-300/50" />
        </span>
      </button>
    </div>

    <div v-else class="m-card mt-4 flex flex-col items-center gap-2 px-5 py-8 text-center">
      <span class="flex h-12 w-12 items-center justify-center rounded-xl bg-gold-400/12">
        <Users class="h-6 w-6 text-gold-300" />
      </span>
      <p class="text-[15px] font-medium text-cream-100">还没有好友群</p>
      <p class="text-[12px] leading-relaxed text-ink-300/60">建一个群，把邀请码发给朋友就能开桌</p>
    </div>

    <div class="mt-4 grid gap-2">
      <button
        type="button"
        class="m-press btn-gold flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl text-sm font-semibold"
        @click="openCreate"
      >
        <Plus class="h-4 w-4" />
        建一个好友群
      </button>
      <button
        type="button"
        class="m-press btn-ghost flex min-h-[46px] items-center justify-center gap-1.5 rounded-xl text-[13px]"
        @click="desktopOpen = true"
      >
        成员管理 / 群资料请在电脑上操作
      </button>
    </div>

    <div class="m-card-flat mt-4 flex items-center gap-3 px-3.5 py-3">
      <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gold-400/20 text-[12px] font-semibold text-gold-100">
        {{ auth.displayName.slice(0, 1) }}
      </span>
      <div class="min-w-0 flex-1">
        <p class="truncate text-[13px] text-cream-100">{{ auth.displayName }}</p>
        <p class="text-[11px] text-ink-300/55">{{ auth.loginId }}</p>
      </div>
      <button type="button" class="btn-ghost flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[11px]" @click="logout">
        <LogOut class="h-3 w-3" />
        退出
      </button>
    </div>

    <DesktopOnlySheet
      :open="desktopOpen"
      feature="成员管理"
      desc="加人、改名、设管理员都要逐条表单，在电脑上操作更稳妥。"
      @close="desktopOpen = false"
    />

    <MobileSheet :open="createOpen" title="建一个好友群" subtitle="群名 2–20 字；群号留空则由服务端生成" @close="createOpen = false">
      <div class="mt-1 space-y-3">
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">群名</span>
          <input v-model="newName" class="field" maxlength="20" placeholder="例如：老同学牌局" />
        </label>
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">自定义群号（可选）</span>
          <input v-model="newCode" class="field" maxlength="8" placeholder="留空自动生成" />
        </label>
        <p v-if="createError" class="rounded-lg border border-vermilion-500/40 bg-vermilion-500/12 px-3 py-2 text-[12px] text-vermilion-400">
          {{ createError }}
        </p>
        <button
          type="button"
          class="m-press btn-gold flex min-h-[48px] w-full items-center justify-center gap-1.5 rounded-xl text-sm font-semibold"
          :disabled="!canCreate || creating"
          @click="submitCreate"
        >
          <Loader2 v-if="creating" class="h-4 w-4 animate-spin" />
          {{ creating ? '创建中…' : '创建并进入' }}
        </button>
        <p class="text-[11px] leading-relaxed text-ink-300/55">
          建群后默认玩法与皮肤也请在电脑上设置；手机端只管打牌。
        </p>
      </div>
    </MobileSheet>
  </div>
</template>
