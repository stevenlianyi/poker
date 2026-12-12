<script setup lang="ts">
import { useRouter } from 'vue-router'

const router = useRouter()
</script>

<template>
  <div class="flex min-h-[70vh] items-center justify-center px-4 py-10">
    <div class="glass w-full max-w-md rounded-2xl px-6 py-10 text-center shadow-table">
      <p class="font-num text-5xl text-gold-300">404</p>
      <h1 class="mt-2 text-lg font-semibold text-cream-100">这张桌子不存在</h1>
      <p class="mt-1 text-[13px] text-ink-300/70">地址可能写错了，回大厅重新进桌吧。</p>
      <div class="mt-5 flex items-center justify-center gap-2">
        <button
          type="button"
          class="btn-ghost rounded-xl px-4 py-2 text-sm"
          @click="router.push({ name: 'groups' })"
        >
          我的好友群
        </button>
        <button
          type="button"
          class="btn-gold rounded-xl px-4 py-2 text-sm font-medium"
          @click="router.push({ name: 'lobby' })"
        >
          回到大厅
        </button>
      </div>
    </div>
  </div>
</template>
