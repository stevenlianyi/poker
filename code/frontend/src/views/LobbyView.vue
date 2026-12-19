<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  BookOpen,
  History,
  Loader2,
  Palette,
  Plus,
  RefreshCw,
  Users
} from 'lucide-vue-next'

import CodeInput from '../components/CodeInput.vue'
import RoomCreateModal from '../components/RoomCreateModal.vue'
import * as historyApi from '../api/history'
import * as roomsApi from '../api/rooms'
import { useAuthStore } from '../stores/auth'
import { useGroupStore } from '../stores/group'
import type { HistoryStats, RoomInfo } from '../types'

/**
 * 大厅（05 §4.3）。
 *
 * 统计条只放场次与胜场，**不涉及任何账户数值**；
 * 牌桌列表来自 `GET /api/rooms?group_code=`，邀请码来自 `GET /api/rooms/code/{code}`。
 * 任何「能不能进」都看服务端 `join` 结果，不在前端猜座位。
 *
 * 布局参照 majiang 大厅：左侧牌桌、右侧邀请码 + 快速入口（S13 后调整）；
 * 好友群切换与「新建 / 管理」入口直接放在大厅顶部，不要求先进 /groups。
 */
const router = useRouter()
const auth = useAuthStore()
const group = useGroupStore()

const ROLE_TEXT: Record<string, string> = { OWNER: '群主', ADMIN: '管理员', MEMBER: '成员' }

const rooms = ref<RoomInfo[]>([])
const roomsLoading = ref(false)
const roomsError = ref('')

const stats = ref<HistoryStats | null>(null)

const inviteCode = ref('')
const inviteError = ref('')
const inviteInvalid = ref(false)
const inviteChecking = ref(false)

const createOpen = ref(false)
const switching = ref(false)

const groupCode = computed(() => group.currentGroupCode)
const hasGroups = computed(() => group.hasGroups)
const canSeeSkins = computed(() => auth.isAdmin || group.canManage)
const defaultFamilyCode = computed(() => group.currentGroup?.default_rule_family_code || '')

function roleText(role: string): string {
  return ROLE_TEXT[role] || ''
}

async function pickGroup(code: string): Promise<void> {
  if (code === groupCode.value || switching.value) return
  switching.value = true
  try {
    await group.switchTo(code)
  } finally {
    switching.value = false
  }
}

function goGroups(): void {
  void router.push({ name: 'groups' })
}

/** 无群时不能开桌（05 §4.3）：所有入口都收口到这里，避免弹窗打开后才发现没有群 */
function openCreate(): void {
  if (!hasGroups.value) return
  createOpen.value = true
}

const STATUS_TEXT: Record<string, string> = {
  OPEN: '等待中',
  PLAYING: '对局中',
  CLOSED: '已结束'
}

const STATUS_CLASS: Record<string, string> = {
  OPEN: 'border-jade-400/50 bg-jade-500/12 text-jade-400',
  PLAYING: 'border-gold-400/55 bg-gold-400/12 text-gold-300',
  CLOSED: 'border-cream-100/15 bg-cream-100/5 text-ink-300/60'
}

const statItems = computed(() => [
  { key: 'group_games', label: '本群场次', value: stats.value?.group_games },
  { key: 'my_games', label: '我的场次', value: stats.value?.my_games },
  { key: 'recent_win', label: '最近胜场', value: stats.value?.recent_win }
])

async function loadRooms(): Promise<void> {
  if (!groupCode.value) return
  roomsLoading.value = true
  roomsError.value = ''
  try {
    const result = await roomsApi.listRooms(groupCode.value)
    rooms.value = result.rooms
  } catch (error) {
    rooms.value = []
    roomsError.value = (error as Error).message
  } finally {
    roomsLoading.value = false
  }
}

/** 与 majiang 一致：大厅每 30 秒自动刷新牌桌列表；页面隐藏时暂停，回到页面立即补一次 */
const AUTO_REFRESH_MS = 30_000
let refreshTimer: ReturnType<typeof setInterval> | null = null

function stopAutoRefresh(): void {
  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
    refreshTimer = null
  }
}

function startAutoRefresh(): void {
  stopAutoRefresh()
  refreshTimer = window.setInterval(() => {
    if (!document.hidden) void loadRooms()
  }, AUTO_REFRESH_MS)
}

function onVisibilityChange(): void {
  if (document.hidden) {
    stopAutoRefresh()
  } else {
    void loadRooms()
    startAutoRefresh()
  }
}

async function loadStats(): Promise<void> {
  stats.value = null
  if (!groupCode.value) return
  stats.value = await historyApi.stats(groupCode.value)
}

function enterRoom(room: RoomInfo): void {
  void router.push({ name: 'room', params: { code: room.room_code } })
}

async function lookupInvite(code: string): Promise<void> {
  if (inviteChecking.value) return
  inviteError.value = ''
  inviteInvalid.value = false
  inviteChecking.value = true
  try {
    const result = await roomsApi.roomByCode(code)
    if (!result.join.can_join && !result.join.can_spectate) {
      inviteInvalid.value = true
      inviteError.value =
        result.join.message ||
        (result.join.need_guest_allow ? '该牌桌不接待客队' : '暂时无法进入这张牌桌')
      return
    }
    void router.push({ name: 'room', params: { code: result.room.room_code } })
  } catch (error) {
    inviteInvalid.value = true
    inviteError.value = (error as Error).message
  } finally {
    inviteChecking.value = false
  }
}

function onInviteUpdate(value: string): void {
  inviteCode.value = value
  if (inviteError.value) {
    inviteError.value = ''
    inviteInvalid.value = false
  }
}

async function onCreated(room: RoomInfo): Promise<void> {
  createOpen.value = false
  await loadRooms()
  void router.push({ name: 'room', params: { code: room.room_code } })
}

function goQuick(name: string): void {
  void router.push({ name })
}

watch(groupCode, () => {
  inviteCode.value = ''
  inviteError.value = ''
  void loadRooms()
  void loadStats()
})

watch(hasGroups, (value) => {
  if (!value) createOpen.value = false
})

onMounted(() => {
  if (!group.groups.length) {
    void group.loadGroups().catch((error: Error) => {
      roomsError.value = error.message
    })
  }
  void loadRooms()
  void loadStats()
  startAutoRefresh()
  document.addEventListener('visibilitychange', onVisibilityChange)
})

onUnmounted(() => {
  stopAutoRefresh()
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>

<template>
  <div class="mx-auto w-full max-w-[1400px] px-4 pb-24 pt-5 sm:px-6 sm:pb-8 sm:pt-7">
    <header class="flex flex-wrap items-center justify-between gap-2">
      <div class="min-w-0">
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">LOBBY</p>
        <h1 class="mt-1 truncate text-xl font-semibold text-cream-100 sm:text-2xl">
          {{ group.currentGroup?.group_name || '大厅' }}
        </h1>
      </div>
      <div v-if="hasGroups" class="flex items-center gap-2">
        <button
          type="button"
          class="btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
          :disabled="roomsLoading"
          @click="loadRooms"
        >
          <RefreshCw class="h-3.5 w-3.5" :class="roomsLoading ? 'animate-spin' : ''" />
          刷新
        </button>
        <button
          type="button"
          class="btn-gold hidden items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-medium sm:flex"
          @click="openCreate"
        >
          <Plus class="h-4 w-4" />
          创建牌桌
        </button>
      </div>
    </header>

    <!-- 好友群切换 + 新建/管理：大厅内直接可见（群主/管理员可进 /groups 建群、加成员） -->
    <div class="mt-3 flex flex-wrap items-center gap-1.5">
      <template v-if="hasGroups">
        <span class="mr-0.5 text-[10px] tracking-[0.18em] text-ink-300/45">好友群</span>
        <button
          v-for="item in group.groups"
          :key="item.group_code"
          type="button"
          class="flex max-w-[180px] items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] transition disabled:opacity-60"
          :class="
            item.group_code === groupCode
              ? 'border-gold-400/60 bg-gold-400/12 text-gold-200'
              : 'border-cream-100/15 bg-cream-100/[0.04] text-ink-300/80 hover:border-gold-400/40 hover:text-cream-100'
          "
          :disabled="switching"
          :title="`${item.group_name} · ${roleText(item.my_role)}`"
          @click="pickGroup(item.group_code)"
        >
          <span class="min-w-0 truncate">{{ item.group_name }}</span>
          <span
            class="shrink-0 text-[10px]"
            :class="item.group_code === groupCode ? 'text-gold-300/80' : 'text-ink-300/45'"
          >
            {{ roleText(item.my_role) }}
          </span>
        </button>
      </template>
      <button
        type="button"
        class="flex items-center gap-1 rounded-full border border-dashed border-gold-400/40 px-2.5 py-1 text-[12px] text-gold-300/90 transition hover:border-gold-400/70 hover:bg-gold-400/10"
        @click="goGroups"
      >
        <Plus class="h-3 w-3" />
        {{ hasGroups ? '新建 / 管理' : '新建 / 管理好友群' }}
      </button>
    </div>

    <!-- 统计条：只有场次与胜场 -->
    <div v-if="hasGroups" class="mt-4 grid grid-cols-3 gap-2">
      <div
        v-for="item in statItems"
        :key="item.key"
        class="glass-soft rounded-xl px-[10px] py-[8px]"
      >
        <p class="text-[10px] tracking-[0.14em] text-ink-300/55">{{ item.label }}</p>
        <p class="mt-0.5 whitespace-nowrap font-num text-[clamp(18px,4vw,24px)] leading-tight text-cream-100">
          {{ item.value === undefined || item.value === null || item.value === '' ? '—' : item.value }}
        </p>
      </div>
    </div>

    <div
      class="mt-5 grid gap-4"
      :class="hasGroups ? 'lg:grid-cols-[minmax(0,1fr)_340px] lg:items-start' : 'mx-auto max-w-md'"
    >
      <!-- 我的牌桌：桌面左栏；手机排到邀请码之后 -->
      <section v-if="hasGroups" class="order-2 min-w-0 lg:order-1 lg:row-span-2">
        <div class="mb-2 flex items-center justify-between">
          <h2 class="text-[15px] font-semibold text-cream-100">我的牌桌</h2>
          <span class="text-[11px] text-ink-300/55">{{ rooms.length }} 桌</span>
        </div>

        <p
          v-if="roomsError"
          class="mb-2 flex items-center justify-between gap-2 rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[12px] text-vermilion-400"
          role="alert"
        >
          {{ roomsError }}
          <button type="button" class="underline" @click="loadRooms">重试</button>
        </p>

        <div v-if="roomsLoading && !rooms.length" class="space-y-2">
          <div v-for="n in 3" :key="n" class="h-20 animate-pulse rounded-xl bg-cream-100/[0.04]" />
        </div>

        <div v-else-if="rooms.length" class="space-y-2">
          <button
            v-for="room in rooms"
            :key="room.rec_id"
            type="button"
            class="glass flex w-full flex-col gap-2 rounded-xl px-3 py-3 text-left transition hover:border-gold-400/40 sm:flex-row sm:items-center sm:gap-3"
            @click="enterRoom(room)"
          >
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2">
                <span class="truncate text-[14px] font-medium text-cream-100">
                  {{ room.room_name }}
                </span>
                <span
                  class="shrink-0 rounded-full border px-1.5 py-0.5 text-[10px]"
                  :class="STATUS_CLASS[room.room_status] || STATUS_CLASS.CLOSED"
                >
                  {{ STATUS_TEXT[room.room_status] || room.room_status }}
                </span>
              </div>
              <p class="mt-0.5 truncate text-[11px] text-ink-300/60">
                {{ room.rule_family_name || room.rule_family_code }} ·
                {{ room.template_name || '模板已冻结' }}
              </p>
              <p class="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-ink-300/50">
                <span class="flex items-center gap-1">
                  <Users class="h-3 w-3" />{{ room.seated_count }}/4
                </span>
                <span>观战 {{ room.spectator_count }}</span>
                <span class="truncate">房主 {{ room.host_name || room.host_login_id }}</span>
              </p>
            </div>
            <div class="shrink-0 text-left sm:text-right">
              <p class="font-num text-[clamp(16px,4.5vw,20px)] tracking-[0.14em] text-gold-300">
                {{ room.room_code }}
              </p>
              <span class="mt-1 inline-flex items-center gap-0.5 text-[11px] text-ink-300/60">
                进入 <ArrowRight class="h-3 w-3" />
              </span>
            </div>
          </button>
        </div>

        <!-- 空状态 -->
        <div
          v-else
          class="felt-panel flex flex-col items-center gap-2 rounded-2xl px-5 py-10 text-center"
        >
          <span class="flex h-12 w-12 items-center justify-center rounded-xl bg-gold-400/12">
            <Plus class="h-6 w-6 text-gold-300" />
          </span>
          <p class="text-[15px] font-medium text-cream-100">还没有牌桌，开一桌吧</p>
          <p class="text-[12px] text-ink-300/60">选玩法族和模板，服务端冻结规则后发 6 位邀请码</p>
          <button
            type="button"
            class="btn-gold mt-1 flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
            @click="openCreate"
          >
            <Plus class="h-4 w-4" />
            创建牌桌
          </button>
        </div>
      </section>

      <!-- 邀请码入房：桌面右栏（手机排在牌桌之前） -->
      <section class="order-1 glass rounded-2xl p-4 lg:order-2">
        <div class="flex items-center justify-between gap-2">
          <div>
            <h2 class="text-[15px] font-semibold text-cream-100">凭邀请码入房</h2>
            <p class="mt-0.5 text-[11px] text-ink-300/60">6 位数字，填满自动查询</p>
          </div>
          <Loader2 v-if="inviteChecking" class="h-4 w-4 animate-spin text-gold-300" />
        </div>
        <div class="mt-3">
          <CodeInput
            :model-value="inviteCode"
            :invalid="inviteInvalid"
            :error="inviteError"
            :disabled="inviteChecking"
            label="邀请码"
            @update:model-value="onInviteUpdate"
            @complete="lookupInvite"
          />
        </div>
      </section>

      <!-- 快速入口 -->
      <aside v-if="hasGroups" class="order-3 space-y-2 lg:order-3">
        <h2 class="text-[15px] font-semibold text-cream-100">快速入口</h2>
        <button
          type="button"
          class="glass flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left transition hover:border-gold-400/40"
          @click="goQuick('rules')"
        >
          <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
            <BookOpen class="h-4 w-4 text-gold-300" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block text-[13px] text-cream-100">规则模板</span>
            <span class="block text-[11px] text-ink-300/55">族能力、预置模板、群模板</span>
          </span>
          <ArrowRight class="h-4 w-4 shrink-0 text-ink-300/50" />
        </button>

        <button
          type="button"
          class="glass flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left transition hover:border-gold-400/40"
          @click="goQuick('history')"
        >
          <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
            <History class="h-4 w-4 text-gold-300" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block text-[13px] text-cream-100">战绩</span>
            <span class="block text-[11px] text-ink-300/55">我的场次与群排行</span>
          </span>
          <ArrowRight class="h-4 w-4 shrink-0 text-ink-300/50" />
        </button>

        <button
          v-if="canSeeSkins"
          type="button"
          class="glass flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left transition hover:border-gold-400/40"
          @click="goQuick('skins')"
        >
          <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
            <Palette class="h-4 w-4 text-gold-300" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block text-[13px] text-cream-100">皮肤</span>
            <span class="block text-[11px] text-ink-300/55">内置牌组与缺图回退</span>
          </span>
          <ArrowRight class="h-4 w-4 shrink-0 text-ink-300/50" />
        </button>

        <!-- 新建 / 管理：与顶部群 tab 同一入口，避免成员找不到群管理 -->
        <button
          type="button"
          class="glass flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left transition hover:border-gold-400/40"
          @click="goGroups"
        >
          <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
            <Users class="h-4 w-4 text-gold-300" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block text-[13px] text-cream-100">新建 / 管理好友群</span>
            <span class="block text-[11px] text-ink-300/55">建群、加成员、默认玩法与皮肤</span>
          </span>
          <ArrowRight class="h-4 w-4 shrink-0 text-ink-300/50" />
        </button>
      </aside>
    </div>

    <!-- <640px 固定动作条（含安全区） -->
    <div
      v-if="hasGroups"
      class="action-bar fixed inset-x-0 bottom-0 z-30 border-t border-gold-400/15 bg-felt-950/92 pt-2 backdrop-blur sm:hidden"
    >
      <button
        type="button"
        class="btn-gold flex w-full items-center justify-center gap-1.5 rounded-xl px-4 py-2.5 text-sm font-semibold"
        @click="openCreate"
      >
        <Plus class="h-4 w-4" />
        创建牌桌
      </button>
    </div>

    <RoomCreateModal
      v-if="hasGroups"
      :open="createOpen"
      :group-code="groupCode"
      :default-family-code="defaultFamilyCode"
      @close="createOpen = false"
      @created="onCreated"
    />
  </div>
</template>
