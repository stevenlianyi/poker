<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, BookOpen, History, Loader2, Palette, Plus, RefreshCw, Users } from 'lucide-vue-next'

import CodeInput from '../../components/CodeInput.vue'
import RoomCreateModal from '../../components/RoomCreateModal.vue'
import * as historyApi from '../../api/history'
import * as roomsApi from '../../api/rooms'
import { useAuthStore } from '../../stores/auth'
import { useGroupStore } from '../../stores/group'
import type { HistoryStats, RoomInfo } from '../../types'
import DesktopOnlySheet from '../components/DesktopOnlySheet.vue'

/**
 * 手机版大厅（05 §4.3 / §4.9）：竖屏单列。
 *
 * 统计条只放场次与胜场，不涉及任何账户数值；牌桌列表来自 `GET /api/rooms`，
 * 邀请码来自 `GET /api/rooms/code/{code}`，能不能进一律看服务端 `join`。
 * 规则模板 / 皮肤 / 成员管理不出半成品页面，统一 DesktopOnlySheet 指回电脑。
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
const switching = ref('')
const desktopFeature = ref('')
const desktopOpen = ref(false)

const groupCode = computed(() => group.currentGroupCode)
const hasGroups = computed(() => group.hasGroups)
const canSeeSkins = computed(() => auth.isAdmin || group.canManage)
const defaultFamilyCode = computed(() => group.currentGroup?.default_rule_family_code || '')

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

function roleText(role: string): string {
  return ROLE_TEXT[role] || ''
}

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
  try {
    stats.value = await historyApi.stats(groupCode.value)
  } catch {
    stats.value = null
  }
}

async function pickGroup(code: string): Promise<void> {
  if (code === groupCode.value || switching.value) return
  switching.value = code
  try {
    await group.switchTo(code)
  } finally {
    switching.value = ''
  }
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
        result.join.message || (result.join.need_guest_allow ? '该牌桌不接待客队' : '暂时无法进入这张牌桌')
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

function openDesktop(feature: string): void {
  desktopFeature.value = feature
  desktopOpen.value = true
}

/** 无群时不能开桌（05 §4.3 / §4.9）：所有入口都收口到这里 */
function openCreate(): void {
  if (!hasGroups.value) return
  createOpen.value = true
}

watch(groupCode, () => {
  inviteCode.value = ''
  inviteError.value = ''
  void loadRooms()
  void loadStats()
})

watch(hasGroups, (value) => {
  if (!value) {
    createOpen.value = false
    desktopOpen.value = false
  }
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
  <div class="m-tabbar-hold m-safe-t px-4 pb-4 pt-4">
    <header class="flex items-start justify-between gap-2">
      <div class="min-w-0">
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">LOBBY</p>
        <h1 class="mt-1 truncate text-xl font-semibold text-cream-100">
          {{ group.currentGroup?.group_name || '大厅' }}
        </h1>
      </div>
      <button
        v-if="hasGroups"
        type="button"
        class="m-press btn-ghost flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-2 text-[12px]"
        :disabled="roomsLoading"
        @click="loadRooms"
      >
        <RefreshCw class="h-3.5 w-3.5" :class="roomsLoading ? 'animate-spin' : ''" />
        刷新
      </button>
    </header>

    <!-- 好友群切换：横向滚动，当前群高亮 -->
    <div v-if="hasGroups" class="m-hscroll -mx-4 mt-3 flex gap-1.5 px-4 pb-1">
      <button
        v-for="item in group.groups"
        :key="item.group_code"
        type="button"
        class="m-press flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-[12px]"
        :class="
          item.group_code === groupCode
            ? 'border-gold-400/60 bg-gold-400/12 text-gold-200'
            : 'border-cream-100/15 bg-cream-100/[0.04] text-ink-300/80'
        "
        :disabled="Boolean(switching)"
        @click="pickGroup(item.group_code)"
      >
        <Loader2 v-if="switching === item.group_code" class="h-3 w-3 animate-spin" />
        <span class="max-w-[120px] truncate">{{ item.group_name }}</span>
        <span class="text-[10px] text-ink-300/50">{{ roleText(item.my_role) }}</span>
      </button>
      <button
        type="button"
        class="m-press flex shrink-0 items-center gap-1 rounded-full border border-dashed border-gold-400/40 px-3 py-1.5 text-[12px] text-gold-300/90"
        @click="router.push({ name: 'groups' })"
      >
        <Plus class="h-3 w-3" />
        管理
      </button>
    </div>
    <!-- 无群状态：只保留建群入口（05 §4.3 / §4.9） -->
    <button
      v-else
      type="button"
      class="m-press m-card mt-3 flex w-full items-center gap-3 px-3.5 py-3 text-left"
      @click="router.push({ name: 'groups' })"
    >
      <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gold-400/12">
        <Users class="h-4 w-4 text-gold-300" />
      </span>
      <span class="min-w-0 flex-1">
        <span class="block text-[13px] font-medium text-cream-100">新建 / 管理好友群</span>
        <span class="block text-[11px] text-ink-300/55">建群后才能开桌，或直接凭邀请码入房</span>
      </span>
      <ArrowRight class="h-4 w-4 shrink-0 text-ink-300/50" />
    </button>

    <!-- 统计条：只有场次与胜场 -->
    <div v-if="hasGroups" class="mt-3 grid grid-cols-3 gap-2">
      <div v-for="item in statItems" :key="item.key" class="m-card-flat px-2.5 py-2">
        <p class="text-[10px] tracking-[0.1em] text-ink-300/55">{{ item.label }}</p>
        <p class="mt-0.5 truncate font-num text-[18px] leading-tight text-cream-100">
          {{ item.value === undefined || item.value === null || item.value === '' ? '—' : item.value }}
        </p>
      </div>
    </div>

    <!-- 开桌 / 邀请码 -->
    <section class="mt-4 grid gap-2">
      <button
        v-if="hasGroups"
        type="button"
        class="m-press btn-gold flex min-h-[48px] items-center justify-center gap-1.5 rounded-xl text-sm font-semibold"
        @click="openCreate"
      >
        <Plus class="h-4 w-4" />
        创建牌桌
      </button>

      <div class="m-card px-3.5 py-3">
        <div class="flex items-center justify-between gap-2">
          <p class="text-[13px] font-medium text-cream-100">凭邀请码入房</p>
          <Loader2 v-if="inviteChecking" class="h-4 w-4 animate-spin text-gold-300" />
        </div>
        <div class="mt-2">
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
      </div>
    </section>

    <!-- 我的牌桌 -->
    <section v-if="hasGroups" class="mt-5">
      <div class="mb-2 flex items-center justify-between">
        <h2 class="text-[14px] font-semibold text-cream-100">我的牌桌</h2>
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
        <div v-for="n in 3" :key="n" class="h-[76px] animate-pulse rounded-2xl bg-cream-100/[0.04]" />
      </div>

      <div v-else-if="rooms.length" class="space-y-2">
        <button
          v-for="room in rooms"
          :key="room.rec_id"
          type="button"
          class="m-card m-press flex w-full items-center gap-3 px-3.5 py-3 text-left"
          @click="enterRoom(room)"
        >
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-1.5">
              <span class="truncate text-[14px] font-medium text-cream-100">{{ room.room_name }}</span>
              <span
                class="shrink-0 rounded-full border px-1.5 py-0.5 text-[10px]"
                :class="STATUS_CLASS[room.room_status] || STATUS_CLASS.CLOSED"
              >
                {{ STATUS_TEXT[room.room_status] || room.room_status }}
              </span>
            </div>
            <p class="mt-0.5 truncate text-[11px] text-ink-300/60">
              {{ room.rule_family_name || room.rule_family_code }} · {{ room.template_name || '模板已冻结' }}
            </p>
            <p class="mt-0.5 flex items-center gap-2 text-[11px] text-ink-300/50">
              <span class="flex items-center gap-1"><Users class="h-3 w-3" />{{ room.seated_count }}/4</span>
              <span>观战 {{ room.spectator_count }}</span>
            </p>
          </div>
          <div class="shrink-0 text-right">
            <p class="font-num text-[18px] leading-none tracking-[0.12em] text-gold-300">{{ room.room_code }}</p>
            <span class="mt-1 inline-flex items-center gap-0.5 text-[11px] text-ink-300/60">
              进入 <ArrowRight class="h-3 w-3" />
            </span>
          </div>
        </button>
      </div>

      <div v-else class="m-card flex flex-col items-center gap-2 px-5 py-8 text-center">
        <span class="flex h-12 w-12 items-center justify-center rounded-xl bg-gold-400/12">
          <Plus class="h-6 w-6 text-gold-300" />
        </span>
        <p class="text-[15px] font-medium text-cream-100">还没有牌桌，开一桌吧</p>
        <p class="text-[11px] leading-relaxed text-ink-300/60">选玩法族和模板，服务端冻结规则后发 6 位邀请码</p>
      </div>
    </section>

    <!-- 更多入口：规则模板 / 皮肤 / 成员管理都指回电脑 -->
    <section v-if="hasGroups" class="mt-5 grid gap-2">
      <button
        type="button"
        class="m-card m-press flex w-full items-center gap-3 px-3.5 py-3 text-left"
        @click="router.push({ name: 'history' })"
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
        type="button"
        class="m-card m-press flex w-full items-center gap-3 px-3.5 py-3 text-left"
        @click="openDesktop('规则模板')"
      >
        <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
          <BookOpen class="h-4 w-4 text-gold-300" />
        </span>
        <span class="min-w-0 flex-1">
          <span class="block text-[13px] text-cream-100">规则模板</span>
          <span class="block text-[11px] text-ink-300/55">族能力、预置模板、群模板</span>
        </span>
        <span class="shrink-0 text-[10px] text-ink-300/45">电脑</span>
      </button>

      <button
        v-if="canSeeSkins"
        type="button"
        class="m-card m-press flex w-full items-center gap-3 px-3.5 py-3 text-left"
        @click="openDesktop('皮肤管理')"
      >
        <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
          <Palette class="h-4 w-4 text-gold-300" />
        </span>
        <span class="min-w-0 flex-1">
          <span class="block text-[13px] text-cream-100">皮肤</span>
          <span class="block text-[11px] text-ink-300/55">内置牌组与缺图回退</span>
        </span>
        <span class="shrink-0 text-[10px] text-ink-300/45">电脑</span>
      </button>

      <button
        type="button"
        class="m-card m-press flex w-full items-center gap-3 px-3.5 py-3 text-left"
        @click="openDesktop('成员管理')"
      >
        <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-gold-400/12">
          <Users class="h-4 w-4 text-gold-300" />
        </span>
        <span class="min-w-0 flex-1">
          <span class="block text-[13px] text-cream-100">成员管理</span>
          <span class="block text-[11px] text-ink-300/55">加人、改名、设管理员</span>
        </span>
        <span class="shrink-0 text-[10px] text-ink-300/45">电脑</span>
      </button>
    </section>

    <DesktopOnlySheet
      v-if="hasGroups"
      :open="desktopOpen"
      :feature="desktopFeature"
      @close="desktopOpen = false"
    />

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
