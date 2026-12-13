<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ImageOff, Loader2, Palette, RefreshCw, ShieldCheck } from 'lucide-vue-next'

import { listSkins, resetSkinCache } from '../api/skins'
import CardFace from '../components/CardFace.vue'
import { useGroupStore } from '../stores/group'
import type { SkinInfo } from '../types'
import { CARD_KEY_GROUPS, FALLBACK_SKIN_CODE, cardAssetUrl, cardInfo } from '../utils/cards'

/**
 * 皮肤管理（05 §4.7、§5）。
 *
 * 一期只读（05 §5.5）：
 *  - 预览卡一张正面 + 一张牌背；56 个 `card_key` 槽位逐张展示；
 *  - 缺图（含 `onerror`）显示 `.asset-slot` 并标「将回退内置牌面」；
 *  - 不渲染上传入口，也没有「保存即生效」的操作；毡面只做只读说明；
 *  - 权限由路由守卫 + 后端 403 双重把关（群主/管理员/系统管理员）。
 */
const group = useGroupStore()

const skins = ref<SkinInfo[]>([])
const fallbackCode = ref(FALLBACK_SKIN_CODE)
const loading = ref(false)
const error = ref('')
const missing = ref<Record<string, boolean>>({})
const reloading = ref(false)

const builtin = computed(
  () => skins.value.find((item) => item.skin_code === FALLBACK_SKIN_CODE) || skins.value[0] || null
)
const groupDefault = computed(
  () => group.currentGroup?.default_skin_code || FALLBACK_SKIN_CODE
)
const groupDefaultAvailable = computed(() =>
  skins.value.some((item) => item.skin_code === groupDefault.value)
)
const missingKeys = computed(() =>
  Object.keys(missing.value).filter((key) => missing.value[key])
)
const missingCount = computed(() => missingKeys.value.length)

const previewFace = 'SA'
const previewBack = 'BACK_BLUE'

const slotGroups = computed(() =>
  CARD_KEY_GROUPS.map((item) => ({
    name: item.name,
    keys: item.keys.map((key) => ({ key, alt: cardInfo(key).alt }))
  }))
)

function assetUrlFor(cardKey: string): string {
  return builtin.value?.assets[cardKey] || cardAssetUrl(cardKey, FALLBACK_SKIN_CODE)
}

function markMissing(cardKey: string): void {
  missing.value = { ...missing.value, [cardKey]: true }
}

async function load(force = false): Promise<void> {
  if (loading.value) return
  loading.value = true
  reloading.value = force
  error.value = ''
  if (force) resetSkinCache()
  try {
    const result = await listSkins(group.currentGroupCode || '')
    skins.value = result.skins
    fallbackCode.value = result.fallback || FALLBACK_SKIN_CODE
    missing.value = {}
  } catch (err) {
    error.value = (err as Error).message || '皮肤清单加载失败'
  } finally {
    loading.value = false
    reloading.value = false
  }
}

watch(
  () => builtin.value?.skin_code,
  () => {
    missing.value = {}
  }
)

onMounted(() => load())
</script>

<template>
  <div class="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6 sm:py-8">
    <header class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">SKINS · READ ONLY</p>
        <h1 class="mt-1 text-xl font-semibold text-cream-100 sm:text-2xl">皮肤管理</h1>
        <p class="mt-1 text-[13px] text-ink-300/70">
          内置牌组 <code class="text-gold-300">{{ fallbackCode }}</code> 随代码发布；一期只读，
          自定义皮肤与上传不开放（05 §5.5）。
        </p>
      </div>
      <button
        type="button"
        class="btn-ghost flex items-center gap-1.5 text-[12px]"
        :disabled="loading"
        @click="load(true)"
      >
        <RefreshCw class="h-3.5 w-3.5" :class="reloading ? 'animate-spin' : ''" />
        重新读取
      </button>
    </header>

    <p
      v-if="error"
      class="mt-4 rounded-lg border border-vermilion-500/40 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-500"
    >
      {{ error }}
      <button type="button" class="ml-2 underline" @click="load(true)">重试</button>
    </p>

    <div v-if="loading && !skins.length" class="mt-6 flex items-center gap-2 text-[13px] text-ink-300/70">
      <Loader2 class="h-4 w-4 animate-spin" />
      正在读取牌面清单…
    </div>

    <div v-else-if="!skins.length" class="mt-6 glass rounded-2xl p-5 text-[13px] text-ink-300/70">
      暂无可用皮肤；内置牌组缺失时请联系管理员（校验见 <code>tests/test_card_assets.py</code>）。
    </div>

    <template v-else>
      <div class="mt-5 grid gap-3 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        <!-- 内置皮肤预览卡：一张正面 + 一张牌背（05 §4.7） -->
        <section class="glass rounded-2xl p-4">
          <div class="flex items-center gap-2">
            <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
              <Palette class="h-4 w-4 text-gold-300" />
            </span>
            <div class="min-w-0">
              <h2 class="truncate text-[14px] font-semibold text-cream-100">
                {{ builtin?.skin_name || fallbackCode }}
              </h2>
              <p class="text-[11px] text-ink-300/55">{{ builtin?.skin_code || fallbackCode }}</p>
            </div>
          </div>

          <div class="mt-4 flex items-end gap-3">
            <CardFace :card-key="previewFace" :width="72" eager />
            <CardFace :card-key="previewBack" :width="72" eager />
          </div>

          <div class="mt-3 flex flex-wrap gap-1.5">
            <span class="badge-family">内置</span>
            <span v-if="builtin?.is_default" class="badge-family">默认</span>
            <span class="badge-family">56 张</span>
            <span class="badge-family">5:7</span>
          </div>

          <dl class="mt-4 space-y-1.5 text-[12px]">
            <div class="flex justify-between gap-3">
              <dt class="text-ink-300/60">牌面槽位</dt>
              <dd class="text-cream-100">{{ builtin?.asset_count || 56 }} / 56</dd>
            </div>
            <div class="flex justify-between gap-3">
              <dt class="text-ink-300/60">牌面比例</dt>
              <dd class="text-cream-100">{{ (builtin?.card_aspect || 0.7143).toFixed(4) }}</dd>
            </div>
            <div class="flex justify-between gap-3">
              <dt class="text-ink-300/60">本群默认</dt>
              <dd class="text-cream-100">{{ groupDefault }}</dd>
            </div>
            <div class="flex justify-between gap-3">
              <dt class="text-ink-300/60">兜底皮肤</dt>
              <dd class="text-cream-100">{{ fallbackCode }}</dd>
            </div>
          </dl>

          <p
            v-if="!groupDefaultAvailable"
            class="mt-3 rounded-lg border border-amber-400/35 bg-amber-400/10 px-2.5 py-2 text-[11px] text-amber-400"
          >
            本群默认皮肤不可用，牌桌将统一回退 {{ fallbackCode }}。
          </p>

          <p class="mt-3 flex items-start gap-1.5 text-[11px] leading-relaxed text-ink-300/60">
            <ShieldCheck class="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-300/70" />
            只读页：群主 / 管理员 / 系统管理员可见；一期不提供上传与删除。
          </p>
        </section>

        <!-- 56 个 card_key 槽位（05 §5.1） -->
        <section class="glass rounded-2xl p-4">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 class="text-[14px] font-semibold text-cream-100">资源槽位</h2>
              <p class="mt-0.5 text-[11px] text-ink-300/55">
                按 card_key 逐张列出；缺图显示占位并标「将回退内置牌面」。
              </p>
            </div>
            <span
              class="rounded-full border px-2 py-0.5 text-[11px]"
              :class="
                missingCount
                  ? 'border-amber-400/40 text-amber-400'
                  : 'border-gold-400/30 text-gold-300'
              "
            >
              {{ missingCount ? `缺图 ${missingCount} 张` : '56 / 56 就绪' }}
            </span>
          </div>

          <div
            v-for="slotGroup in slotGroups"
            :key="slotGroup.name"
            class="mt-4 first:mt-3"
          >
            <h3 class="text-[11px] tracking-[0.12em] text-ink-300/55">{{ slotGroup.name }}</h3>
            <div
              class="mt-2 grid gap-1.5 [grid-template-columns:repeat(auto-fill,minmax(52px,1fr))]"
            >
              <div
                v-for="slot in slotGroup.keys"
                :key="slot.key"
                class="min-w-0"
                :title="`${slot.key} · ${slot.alt}`"
              >
                <div class="relative aspect-[5/7] overflow-hidden rounded-[5px]">
                  <div
                    v-if="missing[slot.key]"
                    class="asset-slot absolute inset-0 gap-0.5 px-0.5 text-[8px] leading-tight"
                  >
                    <ImageOff class="h-3 w-3 text-ink-300/50" />
                    <span class="text-center leading-tight">将回退内置牌面</span>
                  </div>
                  <img
                    v-else
                    :src="assetUrlFor(slot.key)"
                    :alt="slot.alt"
                    class="h-full w-full bg-cream-50 object-contain"
                    loading="lazy"
                    decoding="async"
                    draggable="false"
                    @error="markMissing(slot.key)"
                  />
                </div>
                <p class="mt-0.5 truncate text-center text-[9px] text-ink-300/45">
                  {{ slot.key }}
                </p>
              </div>
            </div>
          </div>

          <p
            class="mt-4 rounded-lg border border-amber-400/35 bg-amber-400/10 px-2.5 py-2 text-[11px] leading-relaxed text-amber-400"
          >
            删除单张只让该张回退 CSS 牌面；整皮肤不可用时统一回退
            <code>{{ fallbackCode }}</code>。牌桌不弹错误，也不阻塞出牌。
          </p>
        </section>
      </div>

      <!-- 毡面：一期只读说明（05 §4.7） -->
      <section class="mt-3 felt-panel rounded-2xl p-4">
        <h2 class="text-[14px] font-semibold text-cream-100">毡面（只读）</h2>
        <p class="mt-1 max-w-3xl text-[12px] leading-relaxed text-ink-300/70">
          毡面只作为 CSS 背景，不改牌面比例与布局；一期不提供毡面资源与上传入口。
          牌桌当前使用内置毡面（<code class="text-gold-300">.felt-panel</code>），
          与皮肤清单相互独立。
        </p>
      </section>
    </template>
  </div>
</template>
