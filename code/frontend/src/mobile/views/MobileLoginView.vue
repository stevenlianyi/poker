<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Eye, EyeOff, Loader2, Lock, ShieldCheck, Smartphone } from 'lucide-vue-next'

import AuthAssistDialog from '../../components/AuthAssistDialog.vue'
import CardFace from '../../components/CardFace.vue'
import * as authApi from '../../api/auth'
import { useAuthStore } from '../../stores/auth'
import type { HealthInfo } from '../../types'

/**
 * 手机版登录（05 §4.9）：竖屏单列，不出现桌面左侧品牌墙与 AppHeader。
 *
 * 口径与桌面 LoginView 一致：手机号 + 口令，失败不区分账号/口令（04 §10.1）；
 * 找回口令常驻、注册按 `/auth/options.register_enabled` 渲染；底部服务状态点 + 版本号。
 */
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const loginId = ref('')
const passwd = ref('')
const showPasswd = ref(false)
const errorMessage = ref('')
const notice = ref('')
const submitting = ref(false)

const assistOpen = ref(false)
const assistMode = ref<'reset' | 'register'>('reset')

const health = ref<HealthInfo | null>(null)
const healthState = ref<'checking' | 'ok' | 'bad'>('checking')

const version = __APP_VERSION__

/** 登录页背景的 3 张浮动牌（纯装饰，不属于玩法牌面清单） */
const decorCards = [
  { key: 'SA', style: 'left-[6%] top-[10%] -rotate-[16deg]' },
  { key: 'HK', style: 'right-[8%] top-[18%] rotate-[14deg]' },
  { key: 'JOKER_BIG', style: 'left-[52%] top-[42%] -rotate-[8deg]' }
]

const healthText = computed(() => {
  if (healthState.value === 'checking') return '正在检测服务'
  if (healthState.value === 'bad') return '服务暂时不可用'
  if (health.value?.account_service && health.value.account_service.ok === false) {
    return '账号服务暂时不可用'
  }
  return '服务正常'
})

const healthColor = computed(() => {
  if (healthState.value === 'checking') return 'bg-amber-400'
  if (healthState.value === 'bad') return 'bg-vermilion-500'
  if (health.value?.account_service && health.value.account_service.ok === false) {
    return 'bg-vermilion-500'
  }
  return 'bg-jade-400'
})

async function checkHealth(): Promise<void> {
  healthState.value = 'checking'
  try {
    health.value = await authApi.health()
    healthState.value = health.value.ok ? 'ok' : 'bad'
  } catch {
    health.value = null
    healthState.value = 'bad'
  }
}

function openAssist(mode: 'reset' | 'register'): void {
  assistMode.value = mode
  assistOpen.value = true
}

function onAssistDone(message: string): void {
  assistOpen.value = false
  notice.value = message
  errorMessage.value = ''
}

async function submit(): Promise<void> {
  if (submitting.value) return
  errorMessage.value = ''
  notice.value = ''

  if (!/^1[3-9]\d{9}$/.test(loginId.value)) {
    errorMessage.value = '请输入正确的手机号'
    return
  }
  if (!passwd.value) {
    errorMessage.value = '请输入口令'
    return
  }

  submitting.value = true
  try {
    await auth.login(loginId.value, passwd.value)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.replace(redirect.startsWith('/') ? redirect : '/')
  } catch (error) {
    errorMessage.value = (error as Error).message
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  void checkHealth()
})
</script>

<template>
  <div class="m-dvh m-safe-t m-safe-x relative flex flex-col overflow-hidden">
    <!-- 背景：3 张浮动牌 + 一层暗色渐变（不抢表单焦点） -->
    <div class="pointer-events-none absolute inset-0 overflow-hidden opacity-[0.12]" aria-hidden="true">
      <div v-for="card in decorCards" :key="card.key" class="absolute w-20" :class="card.style">
        <CardFace :card-key="card.key" :width="80" />
      </div>
    </div>

    <div class="m-vscroll relative z-10 flex flex-1 flex-col px-5 pb-6 pt-8">
      <header class="flex items-center gap-3">
        <span class="flex h-12 w-12 items-center justify-center rounded-xl bg-cream-100 shadow-card">
          <span class="font-num text-2xl font-bold text-vermilion-500">扑</span>
        </span>
        <div>
          <p class="text-lg font-semibold tracking-[0.16em] text-cream-100">好友扑克</p>
          <p class="text-[10px] tracking-[0.3em] text-ink-300/55">FRIENDS POKER · 手机版</p>
        </div>
      </header>

      <h1 class="mt-6 text-[22px] font-semibold leading-snug text-cream-100">
        三族玩法，<span class="text-gold-gradient">一桌打完</span>
      </h1>
      <p class="mt-2 text-[12px] leading-relaxed text-ink-300/75">
        升级(双扣)、拱猪、掼蛋 —— 好友群里发个 6 位邀请码就能开桌。
      </p>

      <ul class="mt-4 space-y-1.5 text-[12px] text-ink-300/70">
        <li class="flex items-center gap-2">
          <ShieldCheck class="h-3.5 w-3.5 shrink-0 text-gold-300" />
          每局有记录，规则快照冻结在开桌那一刻
        </li>
        <li class="flex items-center gap-2">
          <Smartphone class="h-3.5 w-3.5 shrink-0 text-gold-300" />
          竖屏看大厅，横屏打牌，一屏一张桌
        </li>
        <li class="flex items-center gap-2">
          <Lock class="h-3.5 w-3.5 shrink-0 text-gold-300" />
          口令只透传账号服务，不在本系统落明文
        </li>
      </ul>

      <div class="glass mt-6 rounded-2xl p-4">
        <h2 class="text-lg font-semibold text-cream-100">登录</h2>
        <p class="mt-1 text-[12px] text-ink-300/70">用手机号与口令进入你的好友群</p>

        <form class="mt-4 space-y-3" novalidate @submit.prevent="submit">
          <label class="block">
            <span class="mb-1 block text-[12px] text-ink-300/80">手机号</span>
            <input
              v-model.trim="loginId"
              type="tel"
              inputmode="numeric"
              maxlength="11"
              autocomplete="username"
              class="field"
              placeholder="11 位手机号"
              :disabled="submitting"
            />
          </label>

          <label class="block">
            <span class="mb-1 block text-[12px] text-ink-300/80">口令</span>
            <span class="relative block">
              <input
                v-model="passwd"
                :type="showPasswd ? 'text' : 'password'"
                maxlength="32"
                autocomplete="current-password"
                class="field pr-10"
                placeholder="请输入口令"
                :disabled="submitting"
              />
              <button
                type="button"
                class="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-2 text-ink-300/70 transition active:text-cream-100"
                :aria-label="showPasswd ? '隐藏口令' : '显示口令'"
                @click="showPasswd = !showPasswd"
              >
                <EyeOff v-if="showPasswd" class="h-4 w-4" />
                <Eye v-else class="h-4 w-4" />
              </button>
            </span>
          </label>

          <p
            v-if="errorMessage"
            class="animate-shake rounded-lg border border-vermilion-500/40 bg-vermilion-500/12 px-3 py-2 text-[12px] text-vermilion-400"
            role="alert"
          >
            {{ errorMessage }}
          </p>
          <p v-if="notice" class="rounded-lg border border-jade-400/35 bg-jade-500/12 px-3 py-2 text-[12px] text-jade-400">
            {{ notice }}
          </p>

          <button
            type="submit"
            class="m-press btn-gold flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl px-4 text-[15px] font-semibold"
            :disabled="submitting"
          >
            <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
            {{ submitting ? '登录中…' : '登录' }}
          </button>
        </form>

        <div class="mt-3 flex items-center justify-between text-[12px]">
          <button type="button" class="py-1 text-gold-300" @click="openAssist('reset')">找回口令</button>
          <button
            v-if="auth.options.register_enabled"
            type="button"
            class="py-1 text-ink-300/75"
            @click="openAssist('register')"
          >
            注册账号
          </button>
        </div>
      </div>

      <footer class="mt-auto flex items-center justify-between px-1 pt-5 text-[11px] text-ink-300/60">
        <button type="button" class="flex items-center gap-1.5" @click="checkHealth">
          <span class="h-1.5 w-1.5 rounded-full" :class="healthColor" />
          {{ healthText }}
        </button>
        <span class="font-num tracking-[0.08em]">v{{ version }}</span>
      </footer>
    </div>

    <AuthAssistDialog
      :open="assistOpen"
      :mode="assistMode"
      :cooldown-seconds="auth.options.verify_code_cooldown_seconds"
      @close="assistOpen = false"
      @done="onAssistDone"
    />
  </div>
</template>
