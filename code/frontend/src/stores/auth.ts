import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as authApi from '../api/auth'
import { ApiError, getStoredUser, getToken, setStoredUser, setToken } from '../api/http'
import type { AuthOptions, UserInfo } from '../types'

const DEFAULT_OPTIONS: AuthOptions = {
  register_enabled: false,
  password_reset_enabled: true,
  verify_code_cooldown_seconds: 60
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string>(getToken())
  const me = ref<UserInfo | null>(getStoredUser<UserInfo>())
  const options = ref<AuthOptions>({ ...DEFAULT_OPTIONS })
  const loading = ref(false)
  /** 本次启动是否已向 /auth/me 验过 token（刷新后必须验一次，不能只信 localStorage） */
  const sessionChecked = ref(false)

  let meTask: Promise<void> | null = null

  const isLoggedIn = computed(() => Boolean(token.value))
  const isAdmin = computed(() => me.value?.role === 'admin')
  const displayName = computed(() => me.value?.nick_name || me.value?.login_id || '牌友')
  const loginId = computed(() => me.value?.login_id || '')

  function applyUser(user: UserInfo): void {
    me.value = user
    setStoredUser(user)
  }

  function applySession(nextToken: string, user: UserInfo): void {
    token.value = nextToken
    setToken(nextToken)
    applyUser(user)
    sessionChecked.value = true
  }

  function clear(): void {
    token.value = ''
    me.value = null
    setToken('')
    setStoredUser(null)
    sessionChecked.value = false
    meTask = null
  }

  async function login(loginIdValue: string, passwd: string): Promise<void> {
    loading.value = true
    try {
      const session = await authApi.login(loginIdValue, passwd)
      applySession(session.token, session.user)
    } finally {
      loading.value = false
    }
  }

  async function loadMe(force = false): Promise<void> {
    if (!token.value) return
    if (me.value && sessionChecked.value && !force) return
    if (meTask) return meTask
    meTask = authApi
      .me()
      .then((result) => {
        applyUser(result.user)
        sessionChecked.value = true
      })
      .catch((error) => {
        // token 失效由 http.ts 统一清会话；其余错误保持已缓存档案
        if (error instanceof ApiError && error.code === 'UNAUTHORIZED') clear()
        else sessionChecked.value = true
      })
      .finally(() => {
        meTask = null
      })
    return meTask
  }

  async function loadOptions(): Promise<void> {
    try {
      options.value = await authApi.options()
    } catch {
      // 账号服务不可用时入口按关闭处理：不渲染注册、保留找回口令（05 §4.1）
      options.value = { ...DEFAULT_OPTIONS }
    }
  }

  async function logout(): Promise<void> {
    loading.value = true
    try {
      if (token.value) await authApi.logout()
    } catch {
      // A5A0 尽力而为（04 §2）：本地一定清干净
    } finally {
      loading.value = false
      clear()
    }
  }

  return {
    token,
    me,
    options,
    loading,
    sessionChecked,
    isLoggedIn,
    isAdmin,
    displayName,
    loginId,
    login,
    loadMe,
    loadOptions,
    logout,
    clear,
    applyUser
  }
})
