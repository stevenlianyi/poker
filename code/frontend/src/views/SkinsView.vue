<script setup lang="ts">
import { Palette } from 'lucide-vue-next'

import CardFace from '../components/CardFace.vue'
import { useGroupStore } from '../stores/group'

/**
 * 皮肤管理占位（S13 接入，05 §4.7）。
 *
 * 一期只读内置牌组：这里用 `.asset-slot` 预留「缺图 → 回退内置牌面」的位置，
 * 不列 56 键清单（清单来自 `GET /api/skins/{code}/manifest`）。
 */
const group = useGroupStore()
</script>

<template>
  <div class="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6 sm:py-8">
    <header>
      <p class="text-[10px] tracking-[0.28em] text-gold-400/70">SKINS</p>
      <h1 class="mt-1 text-xl font-semibold text-cream-100 sm:text-2xl">皮肤管理</h1>
      <p class="mt-1 text-[13px] text-ink-300/70">
        内置牌组只读；自定义皮肤与上传在 S13 开放，一期不做上传接口。
      </p>
    </header>

    <div class="mt-5 grid gap-3 md:grid-cols-2">
      <section class="glass rounded-2xl p-4">
        <div class="flex items-center gap-2">
          <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
            <Palette class="h-4 w-4 text-gold-300" />
          </span>
          <div>
            <h2 class="text-[14px] font-semibold text-cream-100">
              {{ group.currentGroup?.default_skin_code || 'cc0-classic' }}
            </h2>
            <p class="text-[11px] text-ink-300/55">当前群默认皮肤</p>
          </div>
        </div>

        <div class="mt-4 flex items-end gap-3">
          <CardFace :card-key="'SA'" :width="72" eager />
          <CardFace :card-key="'HK'" :width="72" eager />
          <CardFace :card-key="'BACK_BLUE'" :width="72" eager />
        </div>
        <p class="mt-2 text-[11px] text-ink-300/55">
          示例三张（非牌面清单）：一张正面两张牌背，比例 5:7。
        </p>
      </section>

      <section class="glass rounded-2xl p-4">
        <h2 class="text-[14px] font-semibold text-cream-100">资源槽位</h2>
        <p class="mt-1 text-[11px] text-ink-300/55">
          按 `card_key` 逐张上传；缺图显示占位并标「将回退内置牌面」。
        </p>
        <div class="mt-3 grid grid-cols-3 gap-2">
          <div v-for="n in 6" :key="n" class="asset-slot aspect-[5/7] text-[10px] text-ink-300/50">
            <span>槽位</span>
            <span class="text-center leading-tight">将回退内置牌面</span>
          </div>
        </div>
        <p class="mt-3 rounded-lg border border-amber-400/35 bg-amber-400/10 px-2.5 py-2 text-[11px] text-amber-400">
          S13 前不开放上传；删除单张只让该张回退 CSS 牌面，整皮肤不可用时统一回退 cc0-classic。
        </p>
      </section>
    </div>
  </div>
</template>
