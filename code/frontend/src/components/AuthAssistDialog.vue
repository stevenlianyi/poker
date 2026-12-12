<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Loader2 } from 'lucide-vue-next'

import ModalShell from './common/ModalShell.vue'
import * as authApi from '../api/auth'

/**
 * 找回口令 / 注册（05 §4.1 的辅助入口）。
 *
 * 开关来自 `GET /api/auth/options`（由父组件控制是否渲染入口），
 * 这里只调 04 §2 的 verify-code / password-reset / register，不本地判账号规则。
 */
const props = defineProps<{
  open: boolean
  mode: 'reset' | 'register'
  cooldownSeconds?: number
}>()

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'done', message: string): void
}>()

const loginId = ref('')
const verifyCode = ref('')
const passwd = ref('')
const nickName = ref('')

const sending = ref(false)
const submitting = ref(false)
const message = ref('')
const errorMessage = ref('')
const countdown = ref(0)

let timer: ReturnType<typeof setInterval> | null = null

const isRegister = computed(() => props.mode === 'register')
const title = computed(() => (isRegister.value ? '注册账号' : '找回口令'))
const submitText = computed(() => (isRegister.value ? '注册' : '重置口令'))

const loginError = computed(() => {
  if (!loginId.value) return ''
  return /^1[3-9]\d{9}$/.test(loginId.value) ? '' : '请输入正确的手机号'
})

function stopTimer(): void {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}

function startCountdown(seconds: number): void {
  stopTimer()
  countdown.value = Math.max(0, Math.floor(seconds))
  timer = setInterval(() => {
    countdown.value -= 1
    if (countdown.value <= 0) stopTimer()
  }, 1000)
}

function reset(): void {
  loginId.value = ''
  verifyCode.value = ''
  passwd.value = ''
  nickName.value = ''
  message.value = ''
  errorMessage.value = ''
  countdown.value = 0
  stopTimer()
}

watch(
  () => props.open,
  (open) => {
    if (open) reset()
  },
  { immediate: true }
)

watch(
  () => props.mode,
  () => reset()
)

onBeforeUnmount(stopTimer)

async function sendCode(): Promise<void> {
  if (!/^1[3-9]\d{9}$/.test(loginId.value)) {
    errorMessage.value = '请输入正确的手机号'
    return
  }
  sending.value = true
  errorMessage.value = ''
  message.value = ''
  try {
    const result = await authApi.verifyCode(loginId.value, isRegister.value ? 'register' : 'reset')
    startCountdown(result.cooldown_seconds ?? props.cooldownSeconds ?? 60)
    message.value = '验证码已发送，请查收短信'
  } catch (error) {
    errorMessage.value = (error as Error).message
  } finally {
    sending.value = false
  }
}

async function submit(): Promise<void> {
  if (!/^1[3-9]\d{9}$/.test(loginId.value)) {
    errorMessage.value = '请输入正确的手机号'
    return
  }
  if (!/^\d{6}$/.test(verifyCode.value)) {
    errorMessage.value = '请输入 6 位验证码'
    return
  }
  if (passwd.value.length < 6) {
    errorMessage.value = '密码长度不能少于 6 位'
    return
  }

  submitting.value = true
  errorMessage.value = ''
  message.value = ''
  try {
    if (isRegister.value) {
      await authApi.register({
        login_id: loginId.value,
        passwd: passwd.value,
        verify_code: verifyCode.value,
        nick_name: nickName.value.trim()
      })
      emit('done', '注册成功，请用新账号登录')
    } else {
      await authApi.resetPassword({
        login_id: loginId.value,
        verify_code: verifyCode.value,
        new_passwd: passwd.value
      })
      emit('done', '口令已重置，请用新口令登录')
    }
  } catch (error) {
    errorMessage.value = (error as Error).message
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <ModalShell
    :open="open"
    :title="title"
    subtitle="账号服务由后台统一托管，口令只透传、不在本系统落明文。"
    max-width="max-w-md"
    :close-on-backdrop="!submitting"
    @close="emit('close')"
  >
    <div class="space-y-3">
      <label class="block">
        <span class="mb-1 block text-[12px] text-ink-300/80">手机号</span>
        <input
          v-model.trim="loginId"
          type="tel"
          inputmode="numeric"
          maxlength="11"
          class="field"
          placeholder="11 位手机号"
          :disabled="submitting"
        />
        <span v-if="loginError" class="mt-1 block text-[12px] text-vermilion-400">
          {{ loginError }}
        </span>
      </label>

      <div>
        <span class="mb-1 block text-[12px] text-ink-300/80">短信验证码</span>
        <div class="flex items-center gap-2">
          <input
            v-model.trim="verifyCode"
            type="text"
            inputmode="numeric"
            maxlength="6"
            class="field flex-1 text-center font-num tracking-[0.18em]"
            placeholder="6 位数字"
            :disabled="submitting"
          />
          <button
            type="button"
            class="btn-ghost shrink-0 rounded-xl px-3 py-2 text-[12px]"
            :disabled="sending || countdown > 0 || submitting"
            @click="sendCode"
          >
            <Loader2 v-if="sending" class="mr-1 inline h-3 w-3 animate-spin" />
            {{ countdown > 0 ? `${countdown}s 后重发` : '发送验证码' }}
          </button>
        </div>
      </div>

      <label class="block">
        <span class="mb-1 block text-[12px] text-ink-300/80">
          {{ isRegister ? '设置口令' : '新口令' }}
        </span>
        <input
          v-model="passwd"
          type="password"
          maxlength="32"
          class="field"
          placeholder="至少 6 位"
          :disabled="submitting"
        />
      </label>

      <label v-if="isRegister" class="block">
        <span class="mb-1 block text-[12px] text-ink-300/80">昵称（可选）</span>
        <input v-model="nickName" type="text" maxlength="16" class="field" :disabled="submitting" />
      </label>

      <p v-if="message" class="text-[12px] text-jade-400">{{ message }}</p>
      <p v-if="errorMessage" class="text-[12px] text-vermilion-400" role="alert">
        {{ errorMessage }}
      </p>
    </div>

    <template #footer>
      <div class="flex items-center justify-end gap-2 pb-2">
        <button
          type="button"
          class="btn-ghost rounded-xl px-4 py-2 text-sm"
          :disabled="submitting"
          @click="emit('close')"
        >
          取消
        </button>
        <button
          type="button"
          class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
          :disabled="submitting"
          @click="submit"
        >
          <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
          {{ submitText }}
        </button>
      </div>
    </template>
  </ModalShell>
</template>
