<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ArrowLeft, Construction } from 'lucide-vue-next'

/**
 * 牌桌占位（S9 接入）。
 *
 * 本阶段只保证 `/room/:code` 路由可达与权限链正确：
 * 真正的四席、牌河、手牌、动作条与 WS 重连在 S9 落地，客户端不预生成任何牌型。
 */
defineProps<{ code: string }>()

const router = useRouter()
</script>

<template>
  <div class="mx-auto w-full max-w-3xl px-4 py-6 sm:px-6 sm:py-10">
    <button
      type="button"
      class="btn-ghost mb-4 flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
      @click="router.push({ name: 'lobby' })"
    >
      <ArrowLeft class="h-3.5 w-3.5" />
      回到大厅
    </button>

    <div class="felt-panel flex flex-col items-center gap-3 rounded-[28px] px-6 py-14 text-center shadow-table">
      <span class="flex h-12 w-12 items-center justify-center rounded-xl bg-gold-400/12">
        <Construction class="h-6 w-6 text-gold-300" />
      </span>
      <p class="text-[13px] tracking-[0.2em] text-ink-300/60">邀请码</p>
      <p class="font-num text-4xl tracking-[0.18em] text-gold-300 select-all">{{ code }}</p>
      <h1 class="mt-1 text-lg font-semibold text-cream-100">牌桌界面在 S9 接入</h1>
      <p class="max-w-md text-[13px] leading-relaxed text-ink-300/70">
        四席、牌河、手牌与动作条将按服务端 `state.snapshot` / `legal` 渲染；
        这里先保留入口与路由权限，不做任何本地牌型推断。
      </p>
      <div class="mt-2 flex flex-wrap items-center justify-center gap-2">
        <button
          type="button"
          class="btn-ghost rounded-xl px-4 py-2 text-sm"
          @click="router.push({ name: 'rules' })"
        >
          查看规则模板
        </button>
        <button
          type="button"
          class="btn-gold rounded-xl px-4 py-2 text-sm font-medium"
          @click="router.push({ name: 'lobby' })"
        >
          回大厅
        </button>
      </div>
    </div>
  </div>
</template>
