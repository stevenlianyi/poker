<script setup lang="ts">
import { computed } from 'vue'

import type { MatchView, ScoreView, SeatView, TributeView, TrumpView, WildView } from '../../types'

/**
 * 族信息胶囊（05 §4.5.2）：贴毡面右上留白带，单行可横向滚动。
 *
 * 只搬服务端字段（升级 `trump`/`score`、掼蛋 `wild`/`tribute`、拱猪 `seats[].total_score`
 * 与 `reveal`），不做任何规则推断；超出宽度就横滚，**不把顶栏撑成两行**。
 */
const props = withDefaults(
  defineProps<{
    /** `rule_family_code`：决定走哪一族的胶囊（亮主前 `trump` 为空也不能掉档） */
    family?: string
    seats?: SeatView[]
    trump?: TrumpView | null
    score?: ScoreView | null
    wild?: WildView | null
    tribute?: TributeView | null
    match?: MatchView | null
  }>(),
  { family: '', seats: () => [], trump: null, score: null, wild: null, tribute: null, match: null }
)

interface Chip {
  key: string
  label: string
  value: string
  tone?: 'gold' | 'jade' | 'vermilion' | 'plain'
}

function levelText(value: number | null | undefined): string {
  if (!value) return '—'
  const table: Record<number, string> = { 11: 'J', 12: 'Q', 13: 'K', 14: 'A' }
  return table[value] || String(value)
}

const brightTotal = computed(() =>
  props.seats.reduce((total, seat) => total + (seat.reveal?.bright || 0), 0)
)
const dimTotal = computed(() =>
  props.seats.reduce((total, seat) => total + (seat.reveal?.dim || 0), 0)
)

const guandanLevel = computed(() => {
  const label = props.wild?.label || ''
  if (label) return label.replace(/^[♥♠♣♦]\s*/u, '')
  const value = props.score?.level_no ?? props.match?.level_no
  return value ? levelText(Number(value)) : '—'
})

const tributeText = computed(() => {
  const view = props.tribute
  if (!view || view.mode === 'none') return '不进贡'
  if (view.resisted) return '抗贡'
  const base = view.mode === 'double' ? '双下' : '单下'
  return view.open ? `${base}·进行中` : base
})

function rankName(rank: number): string {
  const seat = props.seats.find((item) => Number(item.rank || 0) === rank)
  return seat?.display_name || '—'
}

/** 族判定：先看 room 的 rule_family_code，缺省再按已有字段猜（老快照兼容） */
const familyKey = computed(() => {
  const code = String(props.family || '')
  if (code) return code
  if (props.wild) return 'guandan'
  if (props.trump) return 'shuangkou'
  return 'gongzhu'
})

const chips = computed<Chip[]>(() => {
  const list: Chip[] = []
  // 升级(双扣)：打 / 主 / 闲家分 / 抠底（未亮主时「主」显示未定，不掉成拱猪口径）
  if (familyKey.value === 'shuangkou') {
    list.push({ key: 'level', label: '打', value: levelText(props.score?.level_no ?? props.match?.level_no), tone: 'gold' })
    list.push({
      key: 'trump',
      label: '主',
      value: props.trump
        ? props.trump.no_trump
          ? '无主'
          : `${props.trump.suit_glyph || ''}${props.trump.suit_name || props.trump.suit || ''}`.trim() || '—'
        : '未定',
      tone: props.trump ? 'gold' : 'plain'
    })
    list.push({ key: 'defender', label: '闲家分', value: props.score ? String(props.score.defender_points ?? 0) : '—' })
    const squeeze = props.score?.squeeze
    list.push({
      key: 'squeeze',
      label: '抠底',
      value: squeeze ? (squeeze.triggered ? String(squeeze.score) : '0') : '—',
      tone: squeeze?.triggered ? 'vermilion' : 'plain'
    })
    return list
  }
  // 掼蛋：打 / 逢人配 / 上下游 / 贡牌
  if (familyKey.value === 'guandan') {
    list.push({ key: 'level', label: '打', value: guandanLevel.value, tone: 'gold' })
    list.push({ key: 'wild', label: '逢人配', value: props.wild?.label || (props.wild ? `♥${props.wild.rank}` : '—'), tone: 'gold' })
    list.push({ key: 'up', label: '上游', value: rankName(1) })
    list.push({ key: 'down', label: '下游', value: rankName(4) })
    list.push({
      key: 'tribute',
      label: '贡牌',
      value: tributeText.value,
      tone: props.tribute?.resisted ? 'vermilion' : 'plain'
    })
    return list
  }
  // 拱猪：累计分（逐席）+ 已亮
  for (const seat of props.seats) {
    if (!seat.occupied) continue
    const total = Number(seat.total_score || 0)
    list.push({
      key: `total-${seat.seat}`,
      label: seat.display_name || `座位${seat.seat + 1}`,
      value: `${total > 0 ? '+' : ''}${total}`,
      tone: total > 0 ? 'jade' : total < 0 ? 'vermilion' : 'plain'
    })
  }
  list.push({ key: 'reveal', label: '已亮', value: `${brightTotal.value}明 / ${dimTotal.value}暗` })
  return list
})
</script>

<template>
  <div class="table-chips" role="group" aria-label="本局信息">
    <span v-for="chip in chips" :key="chip.key" class="table-chip">
      <span class="table-chip-label">{{ chip.label }}</span>
      <span
        class="table-chip-value"
        :class="{
          'text-gold-300': chip.tone === 'gold',
          'text-jade-400': chip.tone === 'jade',
          'text-vermilion-400': chip.tone === 'vermilion'
        }"
      >
        {{ chip.value }}
      </span>
    </span>
  </div>
</template>
