<script setup lang="ts">
import { computed } from 'vue'
import { AlertCircle, Send, WifiOff } from 'lucide-vue-next'

import type { LegalAction } from '../../types'

/**
 * 动作条（05 §4.5.4、§6.1）。
 *
 * 按钮文案一律取服务端 `legal.actions[].label`；这里**不做**任何本地合法性推断：
 * - 亮牌动作每个都是独立按钮（服务端已按可亮性枚举）；
 * - 出牌只在「已选牌集合 === 某个 legal 出牌动作的 cards 集合」时才可提交，
 *   这只是集合比对，不是规则判断；
 * - 未轮到自己时原因提示点名「等待 {当前出牌人} 出牌」（出牌阶段且父组件给了名字），
 *   不再笼统写「等待其他玩家」；`legal` 为空的原因提示 `text-[13px]` 常驻。
 */
const props = withDefaults(
  defineProps<{
    legal: LegalAction[]
    selected?: string[]
    connected?: boolean
    interactive?: boolean
    phase?: string
    dealing?: boolean
    isSpectator?: boolean
    /** 升级(双扣)亮主：本人已提交（服务端已确认或本地乐观禁用） */
    bidSubmitted?: boolean
    /** 服务端错误/断线原因，常驻在按钮上方 */
    reason?: string
    connectionDetail?: string
    /** 当前轮到出牌的玩家昵称（服务端 `turn` 座位），用来说明在等谁 */
    waitingFor?: string
    /** 掼蛋接风：当前轮到的是接风领出位（新一墩首手尚未打出） */
    relay?: boolean
  }>(),
  {
    selected: () => [],
    connected: true,
    interactive: false,
    phase: '',
    dealing: false,
    isSpectator: false,
    bidSubmitted: false,
    reason: '',
    connectionDetail: '',
    waitingFor: '',
    relay: false
  }
)

const emit = defineEmits<{
  (event: 'act', action: LegalAction): void
  (event: 'submit'): void
  (event: 'clear'): void
}>()

function sameSet(left: string[], right: string[]): boolean {
  if (left.length !== right.length) return false
  const a = [...left].sort()
  const b = [...right].sort()
  return a.every((value, index) => value === b[index])
}

const reveals = computed(() => props.legal.filter((item) => item.action === 'reveal'))
/** 拱猪：显式「不亮牌」（07 §2.5，I2）——按座位整局生效，文案取服务端 label（05 §4.5.2） */
const skips = computed(() => props.legal.filter((item) => item.action === 'reveal_skip'))
const plays = computed(() => props.legal.filter((item) => item.action === 'play'))
/** 升级(双扣)：亮主 / 反主，每个候选一个按钮（服务端已按可亮性枚举） */
const bids = computed(() =>
  props.legal.filter((item) => item.action === 'reveal_trump' || item.action === 'counter_trump')
)
/** 升级(双扣)：扣底，必须先选中 `count` 张 */
const buries = computed(() => props.legal.filter((item) => item.action === 'bury_bottom'))
const buryNeed = computed(() => Number(buries.value[0]?.count || 0))
const buryReady = computed(() => buryNeed.value > 0 && props.selected.length === buryNeed.value)
/** 掼蛋：进贡（服务端只给交最大牌那一项）/ 还贡（每张候选一项） */
const tributes = computed(() => props.legal.filter((item) => item.action === 'tribute'))
const returns = computed(() => props.legal.filter((item) => item.action === 'return_tribute'))
/** 掼蛋：跟牌阶段的显式「过」按钮（文案取服务端 label；领出阶段服务端不下发） */
const passes = computed(() => props.legal.filter((item) => item.action === 'pass'))
/** 升级(双扣)：服务端给的「任选」出牌动作（open=true；带 count 时须恰好选 N 张） */
const openPlay = computed(
  () => plays.value.find((item) => item.open === true) || null
)
const others = computed(() =>
  props.legal.filter(
    (item) =>
      ![
        'reveal',
        'reveal_skip',
        'play',
        'pass',
        'reveal_trump',
        'counter_trump',
        'bury_bottom',
        'tribute',
        'return_tribute'
      ].includes(item.action)
  )
)

const matched = computed(() => {
  const exact = plays.value.find(
    (item) => (item.cards || []).length > 0 && sameSet(item.cards || [], props.selected)
  )
  if (exact) return exact
  const open = openPlay.value
  if (open) {
    const need = Number(open.count || 0)
    if (need > 0 ? props.selected.length === need : props.selected.length > 0) return open
  }
  return null
})

const disabled = computed(() => !props.connected || props.dealing)
/** 亮主竞拍：本人已提交后按钮消失/禁用，绝不本地比较权重 */
const bidDisabled = computed(() => disabled.value || !props.interactive || props.bidSubmitted)
/** 亮主按钮只来自服务端 `legal`；本人已提交后不再渲染 */
const visibleBids = computed(() =>
  props.phase === 'bid' && props.bidSubmitted ? [] : bids.value
)
const canSubmit = computed(() => props.interactive && Boolean(matched.value) && !disabled.value)
const submitLabel = computed(() => matched.value?.label || '出牌')
/** 未轮到自己时的等待文案：出牌阶段有名字就点名，其它阶段保持原来的兜底 */
const waitText = computed(() =>
  props.phase === 'play' && props.waitingFor
    ? `等待 ${props.waitingFor} ${props.relay ? '接风领出' : '出牌'}`
    : '等待其他玩家'
)

const reasonLine = computed(() => {
  if (!props.connected) return props.connectionDetail || '连接已断开，正在重连…'
  if (props.isSpectator) return '观战中，不能操作牌局'
  if (props.dealing) return '发牌中…'
  if (props.reason) return props.reason
  if (props.phase === 'settled') return '本局已结算，等待房主开下一局'
  if (props.phase === 'bid' && props.bidSubmitted) {
    return '已提交亮主，等待其他玩家…'
  }
  if (!props.legal.length) {
    // 轮到自己却没有 legal：不是「等待其他玩家」，而是服务端/断线异常，明确提示可刷新重试
    if (props.interactive) return '轮到你，但服务端没有给出可出的牌（请刷新重试）'
    return waitText.value
  }
  if (props.phase === 'reveal' && (reveals.value.length || skips.value.length)) {
    return '亮牌阶段：可明亮/暗亮，也可以点「不亮牌」放弃本局亮牌'
  }
  if (props.phase === 'bid' && bids.value.length) {
    return '亮主阶段：可以亮主/反主，也可以点「不亮主」放弃叫主'
  }
  if (buries.value.length) {
    return `扣底：选 ${buryNeed.value} 张底牌，已选 ${props.selected.length} 张`
  }
  if (tributes.value.length) {
    return '进贡阶段：交出这一张（红桃级牌不参与进贡）'
  }
  if (returns.value.length) {
    return '还贡阶段：从服务端给出的候选里挑一张还回去'
  }
  if (props.interactive && passes.value.length && !plays.value.length) {
    return '轮到你：可以点「过」'
  }
  if (props.interactive && plays.value.length) {
    if (openPlay.value) {
      const need = Number(openPlay.value.count || 0)
      if (need > 0) {
        if (!props.selected.length) return `缺门：可任选 ${need} 张牌（全主牌结构够可毙）`
        if (props.selected.length !== need) return `需选 ${need} 张（已选 ${props.selected.length} 张）`
      }
      if (!props.selected.length) {
        return props.relay
          ? '轮到你接风领出：点牌选择，再按「出牌」'
          : '轮到你出牌：点牌选择，再按「出牌」'
      }
      return matched.value?.label || openPlay.value.label || '出牌'
    }
    if (!props.selected.length) {
      return props.relay
        ? '轮到你接风领出：点牌选择，再按「出牌」'
        : '轮到你出牌：点牌选择，再按「出牌」'
    }
    if (!matched.value) return '这组牌不在服务端给出的可出范围，换一张试试'
    return matched.value.label
  }
  return waitText.value
})

const showPlayButton = computed(() => plays.value.length > 0)

function isRevealSelected(item: LegalAction): boolean {
  const card = item.cards?.[0]
  return Boolean(card) && props.selected.includes(card as string)
}

/** 亮主候选：只转发服务端 legal 里的动作；提交后不可再改 */
function actBid(item: LegalAction): void {
  if (bidDisabled.value) return
  emit('act', item)
}

/** 扣底按钮把当前选中带上，服务端仍会自己校验张数与归属 */
function actBury(item: LegalAction): void {
  if (!buryReady.value) return
  emit('act', { ...item, cards: [...props.selected] })
}
</script>

<template>
  <div class="action-bar action-bar-shell">
    <!-- 原因列保底宽度：窄窗下按钮换行，而不是把原因文案挤成一字一行的竖条
         （U4 实测 768 宽亮牌阶段动作条高度，05 §4.5.1 / §4.5.5） -->
    <div class="flex min-w-[160px] flex-1 flex-col gap-1">
      <p class="action-reason">
        <WifiOff v-if="!connected" class="h-3.5 w-3.5 shrink-0" />
        <AlertCircle v-else-if="reason" class="h-3.5 w-3.5 shrink-0 text-amber-400" />
        <span class="min-w-0">{{ reasonLine }}</span>
      </p>
      <p v-if="interactive" class="action-hint hidden text-[11px] text-ink-300/45 sm:block">
        ←→ 移动 · Space 选中 · Enter 出牌 · Esc 取消
      </p>
    </div>

    <div class="flex flex-wrap items-center justify-end gap-2">
      <span
        v-if="phase === 'bid' && bidSubmitted"
        class="action-bid-done rounded-xl border border-gold-400/35 bg-gold-400/10 px-3 py-2 text-[13px] font-medium text-gold-100"
        role="status"
      >
        已提交
      </span>
      <button
        v-for="item in visibleBids"
        :key="`bid-${item.action}-${(item.cards || []).join('-')}-${item.label}`"
        type="button"
        class="btn-ghost action-bid rounded-xl px-3 py-2 text-[13px] font-medium"
        :disabled="bidDisabled"
        @click="actBid(item)"
      >
        {{ item.label }}
      </button>

      <button
        v-for="item in buries"
        :key="`bury-${item.label}`"
        type="button"
        class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-base font-semibold"
        :disabled="disabled || !buryReady"
        :title="buryReady ? item.label : `先选中 ${buryNeed} 张底牌`"
        @click="actBury(item)"
      >
        <Send class="h-4 w-4" />
        {{ buryReady ? item.label : `扣底（${selected.length}/${buryNeed}）` }}
      </button>

      <button
        v-for="item in tributes"
        :key="`tribute-${(item.cards || []).join('-')}`"
        type="button"
        class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-base font-semibold"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        <Send class="h-4 w-4" />
        {{ item.label }}
      </button>

      <button
        v-for="item in returns"
        :key="`return-${(item.cards || []).join('-')}`"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px] font-medium"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        {{ item.label }}
      </button>

      <button
        v-for="item in reveals"
        :key="`reveal-${item.mode}-${(item.cards || []).join('-')}`"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px] font-medium"
        :class="isRevealSelected(item) ? 'ring-1 ring-gold-300' : ''"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        {{ item.label }}
      </button>

      <!-- 拱猪「不亮牌」：与明亮/暗亮同排，不新增底栏（动作条浮层化留给 I3） -->
      <button
        v-for="item in skips"
        :key="`skip-${item.action}`"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px] font-medium"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        {{ item.label }}
      </button>

      <button
        v-for="item in passes"
        :key="`pass-${item.action}`"
        type="button"
        class="btn-ghost action-pass rounded-xl px-3 py-2 text-[13px] font-medium"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        {{ item.label }}
      </button>

      <button
        v-for="item in others"
        :key="`other-${item.action}-${item.label}`"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px]"
        :disabled="disabled"
        @click="emit('act', item)"
      >
        {{ item.label }}
      </button>

      <button
        v-if="selected.length"
        type="button"
        class="btn-ghost rounded-xl px-3 py-2 text-[13px]"
        :disabled="disabled"
        @click="emit('clear')"
      >
        取消选择
      </button>

      <button
        v-if="showPlayButton"
        type="button"
        class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-base font-semibold"
        :disabled="!canSubmit"
        :title="matched ? matched.label : '先在服务端给出的可出组合里选牌'"
        @click="emit('submit')"
      >
        <Send class="h-4 w-4" />
        {{ submitLabel }}
      </button>
    </div>
  </div>
</template>
