<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { cardAssetUrl, cardInfo } from '../utils/cards'

/**
 * 牌面（05 §5.2、§5.3）。
 *
 * - 只用 `<img>` 显示 SVG；缺图时 `onerror` 切到 CSS 牌面（白底圆角 + 花色字形 + 点数），
 *   不抛异常、不阻塞页面（浏览器仍会在网络面板记一条 404，这是资源缺失的必然结果）；
 * - 角标走默认插槽，是独立 DOM 节点，不参与缺图分支（05 §5.3 硬约束）；
 * - 宽度不小于 44px，横屏 667×375 也不压缩（05 §7）。
 */
const props = withDefaults(
  defineProps<{
    cardKey: string
    skinCode?: string
    /** 固定宽度（px）；不传则按手牌断点 48/56/64 走 */
    width?: number
    /** 断点宽度类（05 §5.2 的牌河 52px 等）；给了就覆盖默认手牌宽度 */
    widthClass?: string
    /** 非本家/不可用牌（05 §5.3「变暗」） */
    dim?: boolean
    /** 选中：上移 + shadow-gold，图片不缩放 */
    selected?: boolean
    /** 最后出牌/可跟牌高亮 */
    highlight?: boolean
    /** 主牌 / 级牌金框（05 §4.5.2，升级(双扣)） */
    gold?: boolean
    /** 首屏手牌用 eager */
    eager?: boolean
  }>(),
  {
    skinCode: 'cc0-classic',
    width: 0,
    widthClass: '',
    dim: false,
    selected: false,
    highlight: false,
    gold: false,
    eager: false
  }
)

const failed = ref(false)

watch(
  () => [props.cardKey, props.skinCode],
  () => {
    failed.value = false
  }
)

const info = computed(() => cardInfo(props.cardKey))
const src = computed(() => cardAssetUrl(props.cardKey, props.skinCode))

const sizeStyle = computed(() =>
  props.width > 0 ? { width: `${Math.max(44, props.width)}px` } : undefined
)

const shellClass = computed(() => [
  'card-face relative shrink-0 select-none',
  props.width > 0 || props.widthClass ? '' : 'w-12 sm:w-14 md:w-16 lg:w-[72px]',
  props.widthClass,
  props.selected ? '-translate-y-2.5 shadow-gold' : 'shadow-card',
  props.highlight ? 'ring-1 ring-gold-300' : '',
  props.gold && !props.highlight ? 'ring-1 ring-gold-400/80' : '',
  props.dim ? 'opacity-45' : ''
])
</script>

<template>
  <div
    class="group/card"
    :class="shellClass"
    :style="sizeStyle"
    :aria-label="info.alt"
    role="img"
  >
    <div
      class="relative w-full overflow-hidden rounded-[5px] bg-cream-50"
      style="aspect-ratio: 5 / 7"
    >
      <!-- 缺图分支：CSS 牌面（05 §5.2） -->
      <div
        v-if="failed"
        class="flex h-full w-full flex-col items-center justify-center gap-0.5 border border-gold-400/30 bg-cream-50"
        :class="info.red ? 'text-vermilion-500' : 'text-ink-900'"
      >
        <template v-if="info.isJoker">
          <span class="font-num text-[15px] font-bold leading-none sm:text-base">
            {{ info.fallbackText.slice(0, 1) }}
          </span>
          <span class="text-[10px] leading-none">{{ info.fallbackText.slice(1) }}</span>
        </template>
        <template v-else-if="info.isBack">
          <span class="text-[10px] tracking-[0.2em] text-ink-400">牌背</span>
        </template>
        <template v-else>
          <span class="font-num text-[15px] font-bold leading-none sm:text-base">
            {{ info.fallbackText }}
          </span>
          <span class="text-sm leading-none">{{ info.glyph }}</span>
        </template>
      </div>

      <!-- 正常分支：SVG 原文件（05 §5.4 不改内容） -->
      <img
        v-else
        :src="src"
        alt=""
        class="absolute inset-0 h-full w-full object-contain"
        :loading="eager ? 'eager' : 'lazy'"
        decoding="async"
        draggable="false"
        @error="failed = true"
      />
    </div>

    <!-- 角标：独立节点，pointer-events-none（05 §5.3） -->
    <div class="pointer-events-none absolute inset-0">
      <slot />
    </div>
  </div>
</template>
