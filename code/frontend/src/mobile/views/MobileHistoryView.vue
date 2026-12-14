<script setup lang="ts">
import HistoryView from '../../views/HistoryView.vue'

/**
 * 手机版战绩（05 §4.9）：直接复用桌面 `HistoryView`。
 *
 * 该页本身就是响应式单列（三 tab、卡片列表、详情抽屉），在 375×667 下可用；
 * 手机端不再另写一份，避免两套口径漂移。只补底部 Tab 的内容让位。
 */
</script>

<template>
  <div class="m-tabbar-hold m-safe-t">
    <HistoryView />
  </div>
</template>
