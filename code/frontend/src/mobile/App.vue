<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { onUnauthorized } from '../api/http'
import { useAuthStore } from '../stores/auth'
import { useGroupStore } from '../stores/group'
import { useRulesStore } from '../stores/rules'
import MobileTabBar from './components/MobileTabBar.vue'

/**
 * 手机版外壳（05 §4.9）：与桌面 App.vue 保持同一套「登录态 → 会话/群/偏好」时序，
 * 只把容器换成 100dvh 的单列布局（iOS 地址栏收放不会把底部 Tab 顶飞），
 * 并且不渲染桌面 AppHeader。
 */
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const group = useGroupStore()
const rules = useRulesStore()

/** 底部 Tab 只在竖屏内页出现：登录页与牌桌页都不挂（牌桌横屏沉浸） */
const showTab = computed(
  () => auth.isLoggedIn && !route.meta.bare && ['lobby', 'groups', 'history'].includes(String(route.name))
)

onUnauthorized(() => {
  auth.clear()
  group.reset()
  rules.reset()
  if (route.name !== 'login') {
    void router.replace({ name: 'login', query: { redirect: route.fullPath } })
  }
})

watch(
  () => auth.token,
  (token) => {
    if (!token) {
      group.reset()
      rules.reset()
    }
  }
)

onMounted(() => {
  void auth.loadOptions()
  if (!auth.isLoggedIn) return
  void auth.loadMe()
  void group.loadGroups().catch(() => undefined)
})
</script>

<template>
  <div class="m-app m-root flex flex-col">
    <router-view />
    <MobileTabBar v-if="showTab" />
  </div>
</template>
