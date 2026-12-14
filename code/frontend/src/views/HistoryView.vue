<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ChevronDown, ChevronUp, History, ListOrdered, Loader2, RefreshCw, Trophy } from 'lucide-vue-next'

import * as historyApi from '../api/history'
import ReplayBoard from '../components/history/ReplayBoard.vue'
import { useGroupStore } from '../stores/group'
import type {
  HistoryGame,
  HistoryGameDetail,
  HistoryRanking,
  HistoryRound,
  HistoryStats,
  ReplayEvent
} from '../types'

/**
 * 战绩（05 §4.6）：三个 tab —— 我的场次 / 群排行 / 场次详情。
 *
 * 只读：所有数字与排序都来自服务端 `history/*`，前端不推算胜率、不重排榜单。
 * 回放按 `seq` 原样重放，没有操作按钮；客队场次在「我的场次」里标「客队」。
 */
const router = useRouter()
const group = useGroupStore()

type TabKey = 'mine' | 'ranking' | 'detail'

const tab = ref<TabKey>('mine')
const tabs: Array<{ key: TabKey; label: string; icon: typeof History }> = [
  { key: 'mine', label: '我的场次', icon: History },
  { key: 'ranking', label: '群排行', icon: Trophy },
  { key: 'detail', label: '场次详情', icon: ListOrdered }
]

const groupCode = computed(() => group.currentGroupCode)

// ---------------------------------------------------------------- 我的场次

const games = ref<HistoryGame[]>([])
const gamesLoading = ref(false)
const gamesError = ref('')
const beforeID = ref(0)
const hasMore = ref(false)
const stats = ref<HistoryStats | null>(null)
const statsLoading = ref(false)
const PAGE_SIZE = 30

const summary = computed(() => [
  { key: 'my_games', label: '场次', value: stats.value?.my_games },
  { key: 'my_wins', label: '胜场', value: stats.value?.my_wins },
  {
    key: 'win_rate',
    label: '胜率',
    value:
      stats.value?.my_games && typeof stats.value?.win_rate === 'number'
        ? `${Math.round(stats.value.win_rate * 100)}%`
        : undefined
  }
])

const STATUS_TEXT: Record<string, string> = {
  FINISHED: '已结束',
  ABORTED: '提前结束',
  PLAYING: '进行中'
}

function formatTime(value: string): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

async function loadStats(): Promise<void> {
  statsLoading.value = true
  try {
    stats.value = await historyApi.myStats(groupCode.value)
  } catch {
    stats.value = null
  } finally {
    statsLoading.value = false
  }
}

async function loadGames(reset = false): Promise<void> {
  if (gamesLoading.value) return
  gamesLoading.value = true
  gamesError.value = ''
  try {
    if (reset) {
      beforeID.value = 0
      games.value = []
    }
    const result = await historyApi.listGames({
      groupCode: '',
      scope: 'mine',
      limit: PAGE_SIZE,
      beforeID: beforeID.value
    })
    games.value = reset ? result.games : [...games.value, ...result.games]
    hasMore.value = result.games.length >= PAGE_SIZE
    if (result.games.length) beforeID.value = result.games[result.games.length - 1].rec_id
  } catch (error) {
    gamesError.value = (error as Error).message
  } finally {
    gamesLoading.value = false
  }
}

// ---------------------------------------------------------------- 群排行

const ranking = ref<HistoryRanking | null>(null)
const rankingLoading = ref(false)
const rankingError = ref('')

const sortLabel = computed(() =>
  ranking.value?.sort_mode === 'points' ? '累计分降序（分高者优）' : '场次胜率 → 总级数'
)

async function loadRanking(): Promise<void> {
  if (!groupCode.value || rankingLoading.value) return
  rankingLoading.value = true
  rankingError.value = ''
  try {
    ranking.value = await historyApi.ranking(groupCode.value)
  } catch (error) {
    ranking.value = null
    rankingError.value = (error as Error).message
  } finally {
    rankingLoading.value = false
  }
}

// ---------------------------------------------------------------- 场次详情

const detail = ref<HistoryGameDetail | null>(null)
const detailLoading = ref(false)
const detailError = ref('')
const expanded = ref<number[]>([])
const replayCache = ref<Record<number, ReplayEvent[] | 'none' | 'loading'>>({})
const detailRequestID = ref(0)

const seatNames = computed<Record<number, string>>(() => {
  const map: Record<number, string> = {}
  for (const player of detail.value?.players || []) {
    map[player.seat] = player.display_name || player.login_id
  }
  return map
})

const roundUnit = computed(() => (detail.value?.rounds[0]?.score_unit === 'point' ? '分' : '级'))

/** 快照里的副数（缺省显示「—」；不在前端推断默认值） */
const deckCount = computed(() => {
  const params = detail.value?.snapshot_summary?.params || {}
  const value = (params as Record<string, unknown>).decks
  return typeof value === 'number' || typeof value === 'string' ? String(value) : '—'
})

function deltaText(value: number): string {
  if (value === 0) return '0'
  return value > 0 ? `+${value}` : `${value}`
}

async function openGame(game: HistoryGame): Promise<void> {
  if (!game.is_mine) return
  tab.value = 'detail'
  await loadDetail(game.rec_id)
}

async function loadDetail(gameID: number): Promise<void> {
  detailRequestID.value += 1
  const requestID = detailRequestID.value
  detailLoading.value = true
  detailError.value = ''
  expanded.value = []
  replayCache.value = {}
  try {
    const result = await historyApi.gameDetail(gameID)
    if (requestID !== detailRequestID.value) return
    detail.value = result
  } catch (error) {
    if (requestID !== detailRequestID.value) return
    detail.value = null
    detailError.value = (error as Error).message
  } finally {
    if (requestID === detailRequestID.value) detailLoading.value = false
  }
}

async function toggleRound(round: HistoryRound): Promise<void> {
  if (!detail.value) return
  const index = expanded.value.indexOf(round.round_no)
  if (index >= 0) {
    expanded.value.splice(index, 1)
    return
  }
  expanded.value.push(round.round_no)
  if (replayCache.value[round.round_no]) return
  if (!round.replay_available) {
    replayCache.value = { ...replayCache.value, [round.round_no]: 'none' }
    return
  }
  replayCache.value = { ...replayCache.value, [round.round_no]: 'loading' }
  try {
    const payload = await historyApi.roundEvents(detail.value.game.rec_id, round.round_no)
    replayCache.value = {
      ...replayCache.value,
      [round.round_no]: payload.replay_available ? payload.events : 'none'
    }
  } catch {
    replayCache.value = { ...replayCache.value, [round.round_no]: 'none' }
  }
}

function replayOf(roundNo: number): ReplayEvent[] {
  const cached = replayCache.value[roundNo]
  return Array.isArray(cached) ? cached : []
}

function goGroups(): void {
  void router.push({ name: 'groups' })
}

// ---------------------------------------------------------------- 生命周期

onMounted(() => {
  void loadGames(true)
  void loadStats()
  if (groupCode.value) void loadRanking()
})

watch(groupCode, () => {
  void loadStats()
  if (groupCode.value) void loadRanking()
})

watch(tab, (value) => {
  if (value === 'ranking' && !ranking.value && groupCode.value) void loadRanking()
})
</script>

<template>
  <div class="mx-auto w-full max-w-4xl px-3 py-5 sm:px-6 sm:py-10">
    <header class="flex items-end justify-between gap-3">
      <div>
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">HISTORY</p>
        <h1 class="mt-1 text-xl font-semibold text-cream-100 sm:text-2xl">战绩</h1>
      </div>
      <button
        type="button"
        class="btn-ghost rounded-lg px-2.5 py-1.5 text-[12px]"
        :disabled="gamesLoading"
        @click="loadGames(true)"
      >
        <RefreshCw class="mr-1 inline h-3 w-3" :class="gamesLoading ? 'animate-spin' : ''" />
        刷新
      </button>
    </header>

    <!-- 三 tab：375px 下等分三列，不横向溢出（05 §7） -->
    <nav class="mt-4 grid grid-cols-3 gap-1 rounded-xl border border-cream-100/10 bg-felt-950/40 p-1" role="tablist">
      <button
        v-for="item in tabs"
        :key="item.key"
        type="button"
        role="tab"
        :aria-selected="tab === item.key"
        class="flex items-center justify-center gap-1 rounded-lg px-1.5 py-2 text-[12px] transition sm:text-[13px]"
        :class="
          tab === item.key
            ? 'bg-gold-400/15 text-gold-300'
            : 'text-ink-300/75 hover:text-cream-100'
        "
        @click="tab = item.key"
      >
        <component :is="item.icon" class="h-3.5 w-3.5 shrink-0" />
        <span class="truncate">{{ item.label }}</span>
      </button>
    </nav>

    <!-- ---------------------------------------------------------------- 我的场次 -->
    <section v-show="tab === 'mine'" class="mt-4 space-y-3">
      <div class="grid grid-cols-3 gap-2">
        <div v-for="item in summary" :key="item.key" class="glass rounded-xl px-3 py-2.5">
          <p class="text-[10px] tracking-[0.18em] text-ink-300/60">{{ item.label }}</p>
          <p class="mt-0.5 font-num text-base text-cream-100">
            <span v-if="statsLoading" class="text-ink-300/50">…</span>
            <span v-else-if="item.value === undefined || item.value === null" class="text-ink-300/50">—</span>
            <span v-else>{{ item.value }}</span>
          </p>
        </div>
      </div>

      <p
        v-if="gamesError"
        class="rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-400"
        role="alert"
      >
        {{ gamesError }}
      </p>

      <div v-if="gamesLoading && !games.length" class="space-y-2">
        <div v-for="n in 3" :key="n" class="h-16 animate-pulse rounded-xl bg-cream-100/[0.04]" />
      </div>

      <p
        v-else-if="!games.length && !gamesError"
        class="felt-panel rounded-2xl px-4 py-10 text-center text-[13px] text-ink-300/70"
      >
        还没有打完的场次。开一桌，打完一局就会出现在这里。
      </p>

      <ul v-else class="space-y-2">
        <li v-for="item in games" :key="item.rec_id">
          <button
            type="button"
            class="w-full rounded-xl border px-3 py-2.5 text-left transition"
            :class="
              item.is_mine
                ? 'border-cream-100/10 bg-cream-100/[0.03] hover:border-gold-400/40'
                : 'cursor-default border-cream-100/8 bg-cream-100/[0.02] opacity-70'
            "
            :disabled="!item.is_mine"
            @click="openGame(item)"
          >
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="badge-family">{{ item.rule_family_name || item.rule_family_code }}</span>
              <span v-if="item.is_guest" class="badge-guest">客队</span>
              <span v-if="item.won" class="badge-group">第 1 名</span>
              <span
                v-if="item.game_status !== 'FINISHED'"
                class="rounded-full border border-amber-400/45 bg-amber-400/10 px-1.5 py-0.5 text-[10px] text-amber-300"
              >
                {{ STATUS_TEXT[item.game_status] || item.game_status }}
              </span>
              <span class="ml-auto font-num text-[10px] text-ink-300/45">{{ item.room_code }}</span>
            </div>

            <div class="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-ink-300/70">
              <span class="truncate">{{ item.group_name || item.group_code }}</span>
              <span>·</span>
              <span>{{ item.round_count }} 局</span>
              <span v-if="item.my_rank">·</span>
              <span v-if="item.my_rank">本场第 {{ item.my_rank }} 名</span>
              <span class="ml-auto">{{ formatTime(item.ended_at || item.started_at) }}</span>
            </div>
          </button>
        </li>
      </ul>

      <button
        v-if="hasMore"
        type="button"
        class="btn-ghost w-full rounded-xl px-3 py-2 text-[12px]"
        :disabled="gamesLoading"
        @click="loadGames(false)"
      >
        <Loader2 v-if="gamesLoading" class="mr-1 inline h-3 w-3 animate-spin" />
        加载更多
      </button>
    </section>

    <!-- ---------------------------------------------------------------- 群排行 -->
    <section v-show="tab === 'ranking'" class="mt-4 space-y-3">
      <div v-if="!groupCode" class="felt-panel rounded-2xl px-4 py-10 text-center">
        <p class="text-[13px] text-ink-300/75">先选一个好友群，才能看群排行。</p>
        <button type="button" class="btn-gold mt-3 rounded-xl px-4 py-2 text-sm" @click="goGroups">
          去选群
        </button>
      </div>

      <template v-else>
        <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-ink-300/65">
          <span class="badge-family">{{ ranking?.rule_family_name || '排行' }}</span>
          <span>{{ ranking?.group_name || groupCode }}</span>
          <span class="ml-auto">排序：{{ sortLabel }}</span>
        </div>

        <p
          v-if="rankingError"
          class="rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-400"
          role="alert"
        >
          {{ rankingError }}
        </p>

        <p v-if="rankingLoading && !ranking" class="py-8 text-center text-[12px] text-ink-300/60">
          <Loader2 class="mr-1 inline h-3 w-3 animate-spin" />读取排行
        </p>

        <p
          v-else-if="ranking && !ranking.ranking.length"
          class="felt-panel rounded-2xl px-4 py-10 text-center text-[13px] text-ink-300/70"
        >
          本群还没有已结束的场次。客队场次不计入排行。
        </p>

        <div v-else-if="ranking" class="overflow-x-auto rounded-xl border border-cream-100/10">
          <table class="w-full border-collapse text-[12px]">
            <thead>
              <tr class="bg-cream-100/[0.04] text-[11px] text-ink-300/60">
                <th class="px-1.5 py-2 text-left font-normal">名次</th>
                <th class="px-1.5 py-2 text-left font-normal">玩家</th>
                <th class="px-1.5 py-2 text-right font-normal">场次</th>
                <th class="px-1.5 py-2 text-right font-normal">胜率</th>
                <th class="px-1.5 py-2 text-right font-normal">总分</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in ranking.ranking"
                :key="row.login_id"
                class="border-t border-cream-100/8"
                :class="row.is_me ? 'bg-gold-400/8' : ''"
              >
                <td class="px-1.5 py-2 font-num text-gold-300">{{ row.rank }}</td>
                <td class="max-w-[110px] truncate px-1.5 py-2 text-cream-100 sm:max-w-[180px]">
                  {{ row.display_name }}
                  <span v-if="row.is_me" class="ml-1 text-[10px] text-gold-400/80">我</span>
                </td>
                <td class="px-1.5 py-2 text-right font-num text-ink-300/80">{{ row.games }}</td>
                <td class="px-1.5 py-2 text-right font-num text-ink-300/80">
                  {{ Math.round(row.win_rate * 100) }}%
                </td>
                <td class="px-1.5 py-2 text-right font-num text-cream-100">{{ row.total_score }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <p class="text-[10px] leading-relaxed text-ink-300/45">
          只统计本群成员在本群房间、已收口的场次；客队与已退出成员不计入。
        </p>
      </template>
    </section>

    <!-- ---------------------------------------------------------------- 场次详情 -->
    <section v-show="tab === 'detail'" class="mt-4 space-y-3">
      <p v-if="detailLoading" class="py-10 text-center text-[12px] text-ink-300/60">
        <Loader2 class="mr-1 inline h-3 w-3 animate-spin" />读取场次
      </p>

      <p
        v-else-if="detailError"
        class="rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-400"
        role="alert"
      >
        {{ detailError }}
      </p>

      <div
        v-else-if="!detail"
        class="felt-panel rounded-2xl px-4 py-10 text-center text-[13px] text-ink-300/70"
      >
        在「我的场次」里点一局，这里会显示快照摘要、逐局得分与只读回放。
      </div>

      <template v-else>
        <div class="glass rounded-2xl p-3">
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="badge-family">{{ detail.game.rule_family_name }}</span>
            <span v-if="detail.game.is_guest" class="badge-guest">客队</span>
            <span class="text-[11px] text-ink-300/60">{{ detail.game.group_name }}</span>
            <span class="ml-auto font-num text-[10px] text-ink-300/45">{{ detail.game.room_code }}</span>
          </div>
          <p class="mt-1.5 text-[11px] text-ink-300/65">
            {{ formatTime(detail.game.started_at) }} — {{ formatTime(detail.game.ended_at) || '未收口' }}
            · {{ detail.game.round_count }} 局 · {{ STATUS_TEXT[detail.game.game_status] || detail.game.game_status }}
          </p>
          <div class="mt-2 grid grid-cols-3 gap-2 text-[11px]">
            <div class="rounded-lg bg-cream-100/[0.03] px-2 py-1.5">
              <p class="text-[10px] text-ink-300/55">模板</p>
              <p class="truncate text-cream-100">{{ detail.snapshot_summary.template_name || '—' }}</p>
            </div>
            <div class="rounded-lg bg-cream-100/[0.03] px-2 py-1.5">
              <p class="text-[10px] text-ink-300/55">快照版本</p>
              <p class="font-num text-cream-100">{{ detail.snapshot_summary.snapshot_version || '—' }}</p>
            </div>
            <div class="rounded-lg bg-cream-100/[0.03] px-2 py-1.5">
              <p class="text-[10px] text-ink-300/55">副数</p>
              <p class="font-num text-cream-100">{{ deckCount }}</p>
            </div>
          </div>
        </div>

        <div class="glass rounded-2xl p-3">
          <p class="mb-2 text-[10px] tracking-[0.24em] text-gold-400/70">参与者</p>
          <ul class="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
            <li
              v-for="player in detail.players"
              :key="player.seat"
              class="rounded-lg border px-2 py-1.5 text-[11px]"
              :class="player.is_me ? 'border-gold-400/45 bg-gold-400/8' : 'border-cream-100/10 bg-cream-100/[0.02]'"
            >
              <div class="flex items-center gap-1">
                <span class="truncate text-cream-100">{{ player.display_name }}</span>
                <span v-if="player.is_guest" class="text-[9px] text-guest">客</span>
              </div>
              <p class="mt-0.5 font-num text-[10px] text-ink-300/60">
                第 {{ player.final_rank || '—' }} 名 · {{ player.total_score }} {{ roundUnit }}
              </p>
            </li>
          </ul>
        </div>

        <div class="glass rounded-2xl p-3">
          <div class="mb-2 flex items-center justify-between">
            <p class="text-[10px] tracking-[0.24em] text-gold-400/70">按局展开</p>
            <span class="text-[10px] text-ink-300/50">回放可用 {{ detail.replay.rounds_available }} 局</span>
          </div>

          <p v-if="!detail.rounds.length" class="py-4 text-center text-[12px] text-ink-300/60">
            本场提前结束，没有结算记录。
          </p>

          <ul v-else class="space-y-1.5">
            <li v-for="round in detail.rounds" :key="round.round_no" class="rounded-xl border border-cream-100/10">
              <button
                type="button"
                class="flex w-full items-center gap-2 px-3 py-2 text-left"
                @click="toggleRound(round)"
              >
                <span class="font-num text-[12px] text-gold-300">第 {{ round.round_no }} 局</span>
                <span v-if="round.trump_suit" class="text-[11px] text-ink-300/60">
                  主 {{ round.trump_suit }}
                </span>
                <span v-else-if="round.level_no" class="text-[11px] text-ink-300/60">
                  级 {{ round.level_no }}
                </span>
                <span
                  v-if="!round.replay_available"
                  class="rounded-full border border-cream-100/15 px-1.5 py-0.5 text-[10px] text-ink-300/55"
                >
                  无回放
                </span>
                <span class="ml-auto flex items-center gap-1 font-num text-[11px] text-ink-300/70">
                  <span
                    v-for="(delta, seat) in round.score_delta"
                    :key="seat"
                    :class="delta > 0 ? 'text-jade-400' : delta < 0 ? 'text-vermilion-400' : 'text-ink-300/50'"
                  >
                    {{ deltaText(delta) }}
                  </span>
                </span>
                <component
                  :is="expanded.includes(round.round_no) ? ChevronUp : ChevronDown"
                  class="h-3.5 w-3.5 shrink-0 text-ink-300/50"
                />
              </button>

              <div v-if="expanded.includes(round.round_no)" class="border-t border-cream-100/8 px-3 py-2">
                <p v-if="round.summary" class="mb-2 text-[11px] leading-relaxed text-ink-300/75">
                  {{ round.summary }}
                </p>
                <p v-if="!round.replay_available" class="text-[11px] text-ink-300/55">
                  无回放：这一局没有事件日志或快照不完整，只显示结算摘要。
                </p>
                <ReplayBoard
                  v-else
                  :events="replayOf(round.round_no)"
                  :family-code="detail.game.rule_family_code"
                  :level-no="round.level_no"
                  :trump-suit="round.trump_suit"
                  :seat-names="seatNames"
                  :loading="replayCache[round.round_no] === 'loading'"
                />
              </div>
            </li>
          </ul>
        </div>
      </template>
    </section>
  </div>
</template>
