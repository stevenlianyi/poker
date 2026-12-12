<script setup lang="ts">
import { useRouter } from 'vue-router'
import { History } from 'lucide-vue-next'

/**
 * 战绩占位（S12 接入）。
 * 不展示任何本地推算的场次/胜负，避免与 historyService 的口径漂移。
 */
const router = useRouter()
</script>

<template>
  <div class="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6 sm:py-10">
    <header>
      <p class="text-[10px] tracking-[0.28em] text-gold-400/70">HISTORY</p>
      <h1 class="mt-1 text-xl font-semibold text-cream-100 sm:text-2xl">战绩</h1>
    </header>

    <div class="felt-panel mt-5 flex flex-col items-center gap-3 rounded-2xl px-6 py-14 text-center shadow-table">
      <span class="flex h-12 w-12 items-center justify-center rounded-xl bg-gold-400/12">
        <History class="h-6 w-6 text-gold-300" />
      </span>
      <h2 class="text-base font-semibold text-cream-100">我的场次、群排行与回放在 S12 接入</h2>
      <p class="max-w-md text-[13px] leading-relaxed text-ink-300/70">
        战绩只读服务端 `history/*`：我的场次、群排行、场次详情与按 seq 重放。
        客队场次会标注「客队」，前端不在这里计算任何胜负。
      </p>
      <button
        type="button"
        class="btn-ghost mt-2 rounded-xl px-4 py-2 text-sm"
        @click="router.push({ name: 'lobby' })"
      >
        回到大厅
      </button>
    </div>
  </div>
</template>
