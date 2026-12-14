<script setup lang="ts">
import { computed } from 'vue'
import { Home, Trophy } from 'lucide-vue-next'

import type { FinishedScore } from '../../types'

/**
 * 整场结束遮罩（05 §4.5.3）。
 *
 * 房间此时已是 `CLOSED`，不依赖手动关桌；提前收桌（`aborted`）要明确标注
 * 「本场提前结束」，不能让玩家以为是正常打满。
 */
const props = withDefaults(
  defineProps<{
    open: boolean
    scores: FinishedScore[]
    aborted?: boolean
    reason?: string | null
    familyName?: string
    roomClosed?: boolean
    /** 升级制玩法族（升级(双扣)/掼蛋）：最终名次按级别，不按累计分 */
    levelMode?: boolean
  }>(),
  {
    aborted: false,
    reason: null,
    familyName: '',
    roomClosed: false,
    levelMode: false
  }
)

const emit = defineEmits<{ (event: 'lobby'): void }>()

const ranked = computed(() => [...props.scores].sort((left, right) => left.rank - right.rank))
const reasonText = computed(() => {
  if (props.aborted) return '本场提前结束'
  if (props.reason === 'target_score') return '累计分达标，本场结束'
  if (props.reason === 'round_limit') return '打满局数，本场结束'
  if (props.reason === 'pass_ace') return '已过 A，本场结束'
  return props.roomClosed ? '房间已关闭' : '本场结束'
})

function signed(value: number): string {
  return `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value)}`
}

/** 级牌数值 → 牌面文案（11–14 记作 J/Q/K/A） */
function levelText(value: number | null | undefined): string {
  if (!value) return '—'
  const table: Record<number, string> = { 11: 'J', 12: 'Q', 13: 'K', 14: 'A' }
  return table[value] || String(value)
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-[60] flex items-center justify-center bg-felt-950/92 px-4 py-6 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="整场结束"
    >
      <div class="glass max-h-full w-full max-w-md overflow-y-auto rounded-2xl px-4 py-5 shadow-table sm:px-5">
        <div class="flex flex-col items-center gap-1 text-center">
          <span class="flex h-11 w-11 items-center justify-center rounded-xl bg-gold-400/12">
            <Trophy class="h-5 w-5 text-gold-300" />
          </span>
          <p class="mt-1 text-[10px] tracking-[0.34em] text-gold-400/70">GAME OVER</p>
          <h2 class="text-xl font-semibold text-cream-100">本场结束</h2>
          <p class="text-[12px] text-ink-300/65">
            {{ familyName || '本场' }} · {{ reasonText }}
          </p>
        </div>

        <div
          v-if="aborted"
          class="mt-3 rounded-xl border border-vermilion-500/40 bg-vermilion-500/10 px-3 py-2 text-center text-[13px] text-vermilion-400"
        >
          本场提前结束：已完成的局保留，未结算的一局作废。
        </div>

        <div class="mt-4 space-y-1.5">
          <div
            v-for="item in ranked"
            :key="item.seat"
            class="flex items-center gap-3 rounded-xl border px-3 py-2"
            :class="item.rank === 1 ? 'border-gold-400/50 bg-gold-400/[0.08]' : 'border-cream-100/10 bg-cream-100/[0.03]'"
          >
            <span class="flex h-6 w-6 items-center justify-center rounded-full bg-gold-400/15 font-num text-[11px] text-gold-300">
              {{ item.rank }}
            </span>
            <span class="min-w-0 flex-1 truncate text-[13px] text-cream-100">{{ item.name || `座位${item.seat + 1}` }}</span>
            <span v-if="levelMode" class="font-num text-[15px] text-gold-300">
              打 {{ levelText(item.total) }}
            </span>
            <span
              v-else
              class="font-num text-[15px]"
              :class="item.total > 0 ? 'text-jade-400' : item.total < 0 ? 'text-vermilion-400' : 'text-ink-300/80'"
            >
              {{ signed(item.total) }}
            </span>
          </div>
          <p v-if="!ranked.length" class="text-center text-[12px] text-ink-300/55">没有最终名次</p>
        </div>

        <p class="mt-3 text-center text-[11px] text-ink-300/45">
          {{ levelMode ? '级别高者优：先过 A 者胜' : '分高者优：累计分最高者胜，越过 ±目标分判负' }}
        </p>

        <button
          type="button"
          class="btn-gold mt-4 flex w-full items-center justify-center gap-1.5 rounded-xl px-4 py-2.5 text-sm font-semibold"
          @click="emit('lobby')"
        >
          <Home class="h-4 w-4" />
          回到大厅
        </button>
      </div>
    </div>
  </Teleport>
</template>
