<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  BookOpen,
  Check,
  ChevronDown,
  History,
  LayoutGrid,
  LogOut,
  Menu,
  Palette,
  Users,
  X
} from 'lucide-vue-next'

import { useAuthStore } from '../stores/auth'
import { useGroupStore } from '../stores/group'
import { useRulesStore } from '../stores/rules'

const ROLE_TEXT: Record<string, string> = { OWNER: '群主', ADMIN: '管理员', MEMBER: '成员' }

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const group = useGroupStore()
const rules = useRulesStore()

const groupMenuOpen = ref(false)
const mobileOpen = ref(false)
const groupWrap = ref<HTMLElement | null>(null)
const switching = ref(false)

const groupName = computed(
  () => group.currentGroup?.group_name || (group.hasGroups ? '未选好友群' : '还没有好友群')
)
const groupBadge = computed(() => (group.hasGroups ? groupName.value || '群' : '群').slice(0, 1))
const roleText = computed(() => ROLE_TEXT[group.myRole] || '')
const canSeeSkins = computed(() => auth.isAdmin || group.canManage)

const navItems = computed(() =>
  [
    { name: 'lobby', label: '大厅', icon: LayoutGrid, active: route.name === 'lobby' },
    { name: 'rules', label: '规则', icon: BookOpen, active: route.name === 'rules' },
    { name: 'history', label: '战绩', icon: History, active: route.name === 'history' }
  ].filter((item) => item.name !== 'rules' || group.hasGroups)
)

function closeMenus(): void {
  groupMenuOpen.value = false
  mobileOpen.value = false
}

function go(target: { name: string }): void {
  closeMenus()
  if (route.name === target.name) return
  void router.push({ name: target.name })
}

async function pickGroup(code: string): Promise<void> {
  groupMenuOpen.value = false
  if (code === group.currentGroupCode) return
  switching.value = true
  try {
    await group.switchTo(code)
  } finally {
    switching.value = false
  }
}

async function logout(): Promise<void> {
  closeMenus()
  await auth.logout()
  void router.replace({ name: 'login' })
}

function onDocPointerDown(event: PointerEvent): void {
  if (!groupMenuOpen.value) return
  const target = event.target as Node | null
  if (groupWrap.value && target && groupWrap.value.contains(target)) return
  groupMenuOpen.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointerDown, true)
  if (!group.groups.length) void group.loadGroups().catch(() => undefined)
  if (!rules.families.length) void rules.loadFamilies().catch(() => undefined)
})

onBeforeUnmount(() => document.removeEventListener('pointerdown', onDocPointerDown, true))
</script>

<template>
  <header
    class="fixed inset-x-0 top-0 z-40 h-16 border-b border-gold-400/15 bg-felt-950/80 backdrop-blur-xl"
  >
    <div class="mx-auto flex h-full max-w-[1400px] items-center gap-2 px-3 sm:gap-3 sm:px-5">
      <button type="button" class="flex min-w-0 items-center gap-2.5" @click="go({ name: 'lobby' })">
        <span
          class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-cream-100 shadow-card"
        >
          <span class="font-num text-lg font-bold text-vermilion-500">扑</span>
        </span>
        <span class="hidden whitespace-nowrap text-left leading-tight lg:block">
          <span class="block text-sm font-semibold tracking-[0.18em] text-cream-100">好友扑克</span>
          <span class="block text-[10px] tracking-[0.28em] text-ink-300/70">FRIENDS POKER</span>
        </span>
      </button>

      <!-- 群切换器：group 徽标 + 群名 + 下拉 -->
      <div ref="groupWrap" class="relative min-w-0">
        <button
          type="button"
          class="flex max-w-[46vw] items-center gap-1.5 rounded-full border border-group/40 bg-group/10 py-1 pl-1 pr-2 text-xs text-cream-100/90 transition hover:border-group/70 sm:max-w-[220px]"
          :aria-expanded="groupMenuOpen"
          aria-label="切换好友群"
          @click="groupMenuOpen = !groupMenuOpen"
        >
          <span
            class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-group text-[11px] font-semibold text-felt-950"
          >
            {{ switching ? '…' : groupBadge }}
          </span>
          <span class="min-w-0 truncate">{{ groupName }}</span>
          <ChevronDown
            class="h-3 w-3 shrink-0 transition"
            :class="groupMenuOpen ? 'rotate-180' : ''"
          />
        </button>

        <transition name="drop">
          <div
            v-if="groupMenuOpen"
            class="absolute left-0 top-full z-50 mt-2 w-[min(280px,calc(100vw-1.5rem))] rounded-xl border border-gold-400/25 bg-felt-950/95 p-2 text-xs shadow-table backdrop-blur"
          >
            <p class="px-2 py-1 text-[10px] tracking-[0.24em] text-gold-400/70">我的好友群</p>
            <button
              v-for="item in group.groups"
              :key="item.group_code"
              type="button"
              class="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left transition"
              :class="
                item.group_code === group.currentGroupCode
                  ? 'bg-gold-400/10 text-cream-100'
                  : 'text-ink-300/85 hover:bg-cream-100/[0.06]'
              "
              @click="pickGroup(item.group_code)"
            >
              <span
                class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-group/80 text-[10px] font-semibold text-felt-950"
              >
                {{ (item.group_name || '群').slice(0, 1) }}
              </span>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-[13px] text-cream-100">{{ item.group_name }}</span>
                <span class="block truncate text-[10px] text-ink-300/60">
                  {{ ROLE_TEXT[item.my_role] || item.my_role }} · {{ item.member_count }} 人
                </span>
              </span>
              <Check
                v-if="item.group_code === group.currentGroupCode"
                class="h-3.5 w-3.5 shrink-0 text-gold-300"
              />
            </button>

            <p v-if="!group.groups.length" class="px-2 py-3 text-center text-[11px] text-ink-300/60">
              还没有好友群
            </p>

            <div class="divider-gold my-1.5" />
            <button
              type="button"
              class="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left text-ink-300/85 transition hover:bg-cream-100/[0.06]"
              @click="go({ name: 'groups' })"
            >
              <Users class="h-3.5 w-3.5 text-gold-300" />
              管理好友群 / 新建
            </button>
          </div>
        </transition>
      </div>

      <nav class="hidden items-center gap-1 md:flex">
        <button
          v-for="item in navItems"
          :key="item.name"
          type="button"
          class="flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-2 text-sm transition"
          :class="
            item.active
              ? 'bg-gold-400/10 text-gold-300'
              : 'text-ink-300/80 hover:bg-cream-100/5 hover:text-cream-100'
          "
          @click="go({ name: item.name })"
        >
          <component :is="item.icon" class="h-4 w-4" />
          {{ item.label }}
        </button>
        <button
          v-if="canSeeSkins"
          type="button"
          class="flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-2 text-sm transition"
          :class="
            route.name === 'skins'
              ? 'bg-gold-400/10 text-gold-300'
              : 'text-ink-300/80 hover:bg-cream-100/5 hover:text-cream-100'
          "
          @click="go({ name: 'skins' })"
        >
          <Palette class="h-4 w-4" />
          皮肤
        </button>
      </nav>

      <div class="ml-auto flex items-center gap-2">
        <!-- 用户胶囊（桌面） -->
        <div
          class="hidden items-center gap-2 rounded-full border border-cream-100/12 bg-cream-100/[0.04] py-1 pl-1 pr-2 md:flex"
        >
          <span
            class="flex h-7 w-7 items-center justify-center rounded-full bg-gold-400/80 text-xs font-semibold text-felt-950"
          >
            {{ auth.displayName.slice(0, 1) }}
          </span>
          <span class="max-w-[108px] truncate text-xs text-cream-100/90">{{ auth.displayName }}</span>
          <span v-if="roleText" class="badge-group hidden xl:inline-flex">{{ roleText }}</span>
          <button
            type="button"
            class="ml-1 rounded-full p-1 text-ink-300/70 transition hover:text-vermilion-400"
            aria-label="退出登录"
            @click="logout"
          >
            <LogOut class="h-3.5 w-3.5" />
          </button>
        </div>

        <!-- <768px：汉堡菜单（05 §3） -->
        <button
          type="button"
          class="rounded-lg border border-cream-100/12 bg-cream-100/[0.04] p-2 text-cream-100/85 md:hidden"
          :aria-expanded="mobileOpen"
          :aria-label="mobileOpen ? '关闭菜单' : '打开菜单'"
          @click="mobileOpen = !mobileOpen"
        >
          <X v-if="mobileOpen" class="h-5 w-5" />
          <Menu v-else class="h-5 w-5" />
        </button>
      </div>
    </div>

    <!-- 移动端菜单 -->
    <transition name="drop">
      <div
        v-if="mobileOpen"
        class="border-b border-gold-400/15 bg-felt-950/97 px-3 pb-3 pt-1 shadow-table backdrop-blur md:hidden"
      >
        <div class="mb-2 flex items-center gap-2 rounded-xl border border-cream-100/10 bg-cream-100/[0.04] px-2 py-2">
          <span
            class="flex h-8 w-8 items-center justify-center rounded-full bg-gold-400/80 text-sm font-semibold text-felt-950"
          >
            {{ auth.displayName.slice(0, 1) }}
          </span>
          <span class="min-w-0 flex-1">
            <span class="block truncate text-sm text-cream-100">{{ auth.displayName }}</span>
            <span class="block truncate text-[11px] text-ink-300/65">
              {{ groupName }}<template v-if="roleText"> · {{ roleText }}</template>
            </span>
          </span>
          <button
            type="button"
            class="btn-ghost flex items-center gap-1 rounded-lg px-2 py-1.5 text-xs"
            @click="logout"
          >
            <LogOut class="h-3.5 w-3.5" />
            退出
          </button>
        </div>

        <div class="grid grid-cols-2 gap-1.5">
          <button
            v-for="item in navItems"
            :key="item.name"
            type="button"
            class="flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm transition"
            :class="
              item.active
                ? 'bg-gold-400/10 text-gold-300'
                : 'text-ink-300/85 hover:bg-cream-100/5'
            "
            @click="go({ name: item.name })"
          >
            <component :is="item.icon" class="h-4 w-4" />
            {{ item.label }}
          </button>
          <button
            v-if="canSeeSkins"
            type="button"
            class="flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm text-ink-300/85 transition hover:bg-cream-100/5"
            @click="go({ name: 'skins' })"
          >
            <Palette class="h-4 w-4" />
            皮肤
          </button>
          <button
            type="button"
            class="flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm text-ink-300/85 transition hover:bg-cream-100/5"
            @click="go({ name: 'groups' })"
          >
            <Users class="h-4 w-4" />
            好友群
          </button>
        </div>
      </div>
    </transition>
  </header>
</template>

<style scoped>
.drop-enter-active,
.drop-leave-active {
  transition: opacity 0.16s ease, transform 0.16s ease;
}
.drop-enter-from,
.drop-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
@media (prefers-reduced-motion: reduce) {
  .drop-enter-active,
  .drop-leave-active {
    transition: none;
  }
}
</style>
