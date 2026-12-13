<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { onUnauthorized } from './api/http'
import { bindAudioGestures } from './audio/audioManager'
import { initSoundPrefs } from './audio/soundPrefs'
import AppHeader from './components/AppHeader.vue'
import { useAuthStore } from './stores/auth'
import { useGroupStore } from './stores/group'
import { useRulesStore } from './stores/rules'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const group = useGroupStore()
const rules = useRulesStore()

const showHeader = computed(() => auth.isLoggedIn && !route.meta.bare)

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

// 切换群后权限可能变窄：停在 /admin/skins 或群内页面时立即回到有权限的位置
watch(
  () => [auth.isAdmin, group.canManage, group.hasGroups] as const,
  () => {
    // 退出登录时先清 store 再跳转：这里不能把当前页当成「权限变窄」再踢一次
    if (!auth.isLoggedIn) return
    if (route.meta.requiresAdmin && !auth.isAdmin && !group.canManage) {
      void router.replace({ name: 'lobby' })
      return
    }
    if (route.meta.requiresGroup && !group.hasGroups) {
      void router.replace({ name: 'groups' })
    }
  }
)

onMounted(() => {
  // 08 §5：本地偏好即时生效；首次手势前不播放、不弹提示
  initSoundPrefs()
  bindAudioGestures()
  void auth.loadOptions()
  if (!auth.isLoggedIn) return
  void auth.loadMe()
  void group.loadGroups().catch(() => undefined)
})
</script>

<template>
  <div class="flex min-h-screen flex-col">
    <AppHeader v-if="showHeader" />
    <main class="flex-1" :class="showHeader ? 'pt-16' : ''">
      <router-view />
    </main>
  </div>
</template>
