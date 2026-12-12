<script setup lang="ts">
import { computed } from 'vue'

/**
 * 牌面角标（05 §5.3）。
 *
 * 必须是独立 DOM 节点，由 `CardFace` 的默认插槽渲染在图片之后；
 * 不得插进牌面 `v-if / v-else-if / v-else` 链中间，否则缺图回退分支会被吞掉。
 */
const props = withDefaults(
  defineProps<{
    /** bright=明亮 / dim=暗亮 / score=分牌 / count=重复张数 / trump=主牌级牌 / wild=逢人配 */
    variant?: 'bright' | 'dim' | 'score' | 'count' | 'trump' | 'wild'
    text: string
    /** 分牌正负：颜色之外必须有符号（05 §4.5.2） */
    sign?: 'plus' | 'minus' | 'none'
    title?: string
  }>(),
  { variant: 'bright', sign: 'none', title: '' }
)

const classList = computed(() => {
  switch (props.variant) {
    case 'dim':
      return 'badge-reveal'
    case 'score':
      return 'score-chip'
    case 'count':
      return 'card-count'
    case 'trump':
      return 'badge-trump'
    case 'wild':
      return 'badge-wild'
    default:
      return 'badge-reveal'
  }
})

const dataSign = computed(() => (props.variant === 'score' ? props.sign : undefined))
const dataMode = computed(() => (props.variant === 'dim' ? 'dim' : undefined))
</script>

<template>
  <span :class="classList" :data-mode="dataMode" :data-sign="dataSign" :title="title || text">
    {{ text }}
  </span>
</template>
