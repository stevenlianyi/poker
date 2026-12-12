<script setup lang="ts">
import { computed } from 'vue'
import { Eye, Users } from 'lucide-vue-next'

import type { SeatView } from '../../types'

/**
 * 观战选择层（05 §4.5.3、04 §9.8）。
 *
 * 4 张座位卡 + 围观 x/10；满员置灰；切换/取消跟随；
 * 目标离座后由 store 把 `spectate` 置空，本组件自动回到选择层。
 */
const props = withDefaults(
  defineProps<{
    seats: SeatView[]
    targetLoginId?: string | null
    limit?: number
    connected?: boolean
  }>(),
  { targetLoginId: null, limit: 10, connected: true }
)

const emit = defineEmits<{
  (event: 'select', seat: number): void
  (event: 'cancel'): void
}>()

interface SeatCard {
  seat: number
  view: SeatView | null
  viewerCount: number
  full: boolean
  followed: boolean
  disabled: boolean
}

const cards = computed<SeatCard[]>(() =>
  [0, 1, 2, 3].map((seat) => {
    const view = props.seats[seat] || null
    const viewerCount = view?.spectator_count || 0
    const followed = Boolean(view && props.targetLoginId && view.login_id === props.targetLoginId)
    const full = viewerCount >= props.limit && !followed
    return {
      seat,
      view: view && view.login_id ? view : null,
      viewerCount,
      full,
      followed,
      disabled: !view || !view.login_id || full
    }
  })
)

function pick(card: SeatCard): void {
  if (card.disabled) return
  emit('select', card.seat)
}
</script>

<template>
  <div class="glass flex flex-col gap-2.5 rounded-2xl px-3 py-3">
    <div class="flex items-center gap-1.5">
      <Eye class="h-3.5 w-3.5 text-gold-300" />
      <p class="text-[12px] text-cream-100">选一位玩家观战，只能看到他的手牌</p>
    </div>

    <div class="grid grid-cols-2 gap-2 lg:grid-cols-4">
      <button
        v-for="card in cards"
        :key="card.seat"
        type="button"
        class="flex min-h-[64px] flex-col justify-between rounded-xl border px-2.5 py-2 text-left transition"
        :class="[
          card.followed
            ? 'border-gold-400/70 bg-gold-400/12'
            : card.disabled
              ? 'cursor-not-allowed border-cream-100/8 bg-cream-100/[0.02] opacity-55'
              : 'border-cream-100/12 bg-cream-100/[0.03] hover:border-gold-400/40 hover:bg-gold-400/[0.06]'
        ]"
        :disabled="card.disabled || !connected"
        :aria-label="`观战 ${card.view?.display_name || '空座'}，围观 ${card.viewerCount}/${limit}`"
        @click="pick(card)"
      >
        <div class="flex items-center gap-2">
          <span
            v-if="card.view"
            class="flex h-7 w-7 items-center justify-center rounded-full bg-gold-400/20 text-[11px] font-semibold text-gold-200"
          >
            {{ (card.view.display_name || '?').slice(0, 1) }}
          </span>
          <span
            v-else
            class="flex h-7 w-7 items-center justify-center rounded-full border border-dashed border-cream-100/25 text-[10px] text-ink-300/50"
          >
            空
          </span>
          <div class="min-w-0">
            <p class="truncate text-[12px] text-cream-100">
              {{ card.view ? card.view.display_name || '牌友' : `座位 ${card.seat + 1}` }}
            </p>
            <p class="text-[10px] text-ink-300/60">
              {{ card.view ? (card.view.connected ? '在座' : '已断线') : '空座' }}
            </p>
          </div>
        </div>

        <div class="mt-1 flex items-center gap-1 text-[10px]">
          <Users class="h-3 w-3 text-gold-400/70" />
          <span v-if="card.full" class="text-vermilion-400">已满 {{ card.viewerCount }}/{{ limit }}</span>
          <span v-else class="text-ink-300/70">围观 {{ card.viewerCount }}/{{ limit }}</span>
          <span v-if="card.followed" class="ml-auto text-gold-300">跟随中</span>
        </div>
      </button>
    </div>

    <button
      v-if="targetLoginId"
      type="button"
      class="btn-ghost w-full rounded-lg py-2 text-[12px]"
      @click="emit('cancel')"
    >
      取消跟随
    </button>
  </div>
</template>
