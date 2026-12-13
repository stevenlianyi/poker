<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  Ban,
  Check,
  Crown,
  Edit3,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users
} from 'lucide-vue-next'

import ModalShell from '../components/common/ModalShell.vue'
import * as groupsApi from '../api/groups'
import { listSkins } from '../api/skins'
import { useAuthStore } from '../stores/auth'
import { useGroupStore } from '../stores/group'
import { useRulesStore } from '../stores/rules'
import type { GroupInfo, GroupMember } from '../types'

/**
 * 好友群（05 §4.2）：列表、创建、切换，以及参照 majiang 的群资料编辑与成员管理。
 *
 * 组织单位是「好友群」；成员由群主/管理员按登录号（手机号）添加，不做申请加入。
 * 服务端已有群/成员写端点，本页只组装交互，不新增后端协议。
 */
const router = useRouter()
const auth = useAuthStore()
const group = useGroupStore()
const rules = useRulesStore()

const PHONE_PATTERN = /^1[3-9]\d{9}$/
const ROLE_TEXT: Record<string, string> = { OWNER: '群主', ADMIN: '管理员', MEMBER: '成员' }
const STATUS_TEXT: Record<string, string> = { ACTIVE: '正常', DISABLED: '已停用', LEFT: '已退出' }
const ROLE_WEIGHT: Record<string, number> = { OWNER: 0, ADMIN: 1, MEMBER: 2 }
const STATUS_WEIGHT: Record<string, number> = { ACTIVE: 0, DISABLED: 1, LEFT: 2 }

type MemberAction = 'role' | 'status' | 'remove' | 'transfer'

const loadError = ref('')
const enteringCode = ref('')

const createOpen = ref(false)
const createName = ref('')
const createCode = ref('')
const createError = ref('')
const creating = ref(false)

const editGroup = ref<GroupInfo | null>(null)
const editName = ref('')
const editFamily = ref('')
const editSkin = ref('')
const editSkins = ref<string[]>([])
const editError = ref('')
const editNotice = ref('')
const savingEdit = ref(false)

const memberGroup = ref<GroupInfo | null>(null)
const members = ref<GroupMember[]>([])
const membersLoading = ref(false)
const memberError = ref('')
const memberNotice = ref('')
const addLoginId = ref('')
const addRole = ref<'ADMIN' | 'MEMBER'>('MEMBER')
const addingMember = ref(false)
const actingLoginId = ref('')
const pendingMember = ref<{ member: GroupMember; action: MemberAction; label: string } | null>(null)

const renameTarget = ref<GroupMember | null>(null)
const renameValue = ref('')
const renameError = ref('')
const renaming = ref(false)

const nameError = computed(() => {
  const name = createName.value.trim()
  if (!name) return '请填写好友群名称'
  if (name.length > 64) return '名称最多 64 字'
  return ''
})

const codeError = computed(() => {
  const code = createCode.value.trim()
  if (!code) return ''
  return /^[a-z0-9_]{2,32}$/.test(code)
    ? ''
    : '群编码只能用小写字母、数字与下划线，2–32 位'
})

const canCreate = computed(
  () => !nameError.value && !codeError.value && !creating.value
)

const editNameError = computed(() => {
  const name = editName.value.trim()
  if (!name) return '请填写好友群名称'
  if (name.length > 64) return '名称最多 64 字'
  return ''
})

const canManage = (item: GroupInfo): boolean =>
  item.my_role === 'OWNER' || item.my_role === 'ADMIN'

const memberCanManage = computed(() => {
  const item = memberGroup.value
  return !!item && canManage(item)
})

const memberIsOwner = computed(() => memberGroup.value?.my_role === 'OWNER')

const sortedMembers = computed(() =>
  [...members.value].sort(
    (a, b) =>
      (ROLE_WEIGHT[a.member_role] ?? 9) - (ROLE_WEIGHT[b.member_role] ?? 9) ||
      (STATUS_WEIGHT[a.member_status] ?? 9) - (STATUS_WEIGHT[b.member_status] ?? 9) ||
      a.login_id.localeCompare(b.login_id)
  )
)

const skinOptions = computed(() => {
  const options = [...editSkins.value]
  const current = editGroup.value?.default_skin_code || ''
  if (current && !options.includes(current)) options.unshift(current)
  return options
})

function familyName(code: string): string {
  return rules.familyByCode(code)?.rule_family_name || code || '未设置'
}

function formatTime(raw: string): string {
  const text = (raw || '').trim()
  if (/^\d{14}$/.test(text)) {
    return `${text.slice(0, 4)}-${text.slice(4, 6)}-${text.slice(6, 8)} ${text.slice(8, 10)}:${text.slice(10, 12)}`
  }
  return text.length >= 16 ? `${text.slice(0, 10)} ${text.slice(11, 16)}` : text || '—'
}

function displayName(member: GroupMember): string {
  return member.nick_name || member.login_id
}

async function load(): Promise<void> {
  loadError.value = ''
  try {
    await group.loadGroups(true)
  } catch (error) {
    loadError.value = (error as Error).message
  }
  if (!rules.families.length) void rules.loadFamilies().catch(() => undefined)
}

async function enter(code: string): Promise<void> {
  if (enteringCode.value) return
  enteringCode.value = code
  try {
    await group.switchTo(code)
    await router.push({ name: 'lobby' })
  } finally {
    enteringCode.value = ''
  }
}

function openCreate(): void {
  createOpen.value = true
  createName.value = ''
  createCode.value = ''
  createError.value = ''
}

async function submitCreate(): Promise<void> {
  if (!canCreate.value) return
  creating.value = true
  createError.value = ''
  try {
    const created = await group.create(createName.value.trim(), createCode.value.trim())
    createOpen.value = false
    await enter(created.group_code)
  } catch (error) {
    createError.value = (error as Error).message
  } finally {
    creating.value = false
  }
}

function openEdit(item: GroupInfo): void {
  if (!canManage(item)) return
  editGroup.value = item
  editName.value = item.group_name
  editFamily.value = item.default_rule_family_code
  editSkin.value = item.default_skin_code
  editSkins.value = []
  editError.value = ''
  editNotice.value = ''
  void listSkins(item.group_code)
    .then((result) => {
      editSkins.value = result.skins.map((skin) => skin.skin_code)
    })
    .catch(() => undefined)
}

async function submitEdit(): Promise<void> {
  const item = editGroup.value
  if (!item || editNameError.value || savingEdit.value) return
  savingEdit.value = true
  editError.value = ''
  editNotice.value = ''
  try {
    const payload: {
      group_name: string
      default_rule_family_code?: string
      default_skin_code?: string
    } = { group_name: editName.value.trim() }
    // 服务端跳过空串：未设置的字段不发，已设置的字段只发有效编码
    if (editFamily.value.trim()) payload.default_rule_family_code = editFamily.value.trim()
    if (editSkin.value.trim()) payload.default_skin_code = editSkin.value.trim()
    await groupsApi.updateGroup(item.group_code, payload)
    await group.loadGroups(true)
    editNotice.value = '群资料已保存'
  } catch (error) {
    editError.value = (error as Error).message
  } finally {
    savingEdit.value = false
  }
}

function openMembers(item: GroupInfo): void {
  memberGroup.value = item
  members.value = []
  memberError.value = ''
  memberNotice.value = ''
  addLoginId.value = ''
  addRole.value = 'MEMBER'
  pendingMember.value = null
  renameTarget.value = null
  void loadMembers()
}

async function loadMembers(): Promise<void> {
  const item = memberGroup.value
  if (!item) return
  membersLoading.value = true
  try {
    const result = await groupsApi.listMembers(item.group_code)
    members.value = result.members
  } catch (error) {
    memberError.value = (error as Error).message
  } finally {
    membersLoading.value = false
  }
}

async function refreshGroups(): Promise<void> {
  try {
    await group.loadGroups(true)
    const updated = group.groups.find(
      (item) => item.group_code === memberGroup.value?.group_code
    )
    if (updated) memberGroup.value = updated
  } catch {
    // 群列表刷新失败不覆盖当前成员管理的操作结果
  }
}

async function submitAddMember(): Promise<void> {
  const item = memberGroup.value
  const loginId = addLoginId.value.trim()
  if (!item || !PHONE_PATTERN.test(loginId) || addingMember.value) return
  addingMember.value = true
  memberError.value = ''
  memberNotice.value = ''
  try {
    await groupsApi.addMember(item.group_code, {
      login_id: loginId,
      member_role: addRole.value
    })
    addLoginId.value = ''
    memberNotice.value = `已添加成员 ${loginId}`
    await loadMembers()
    await refreshGroups()
  } catch (error) {
    memberError.value = (error as Error).message
  } finally {
    addingMember.value = false
  }
}

function isSelf(member: GroupMember): boolean {
  return member.login_id === auth.loginId
}

/** 群主/管理员可改成员昵称；群主昵称只有本人能改（与 majiang 同口径） */
function canRename(member: GroupMember): boolean {
  return (
    memberCanManage.value &&
    member.member_status !== 'LEFT' &&
    (member.member_role !== 'OWNER' || isSelf(member))
  )
}

function openRename(member: GroupMember): void {
  if (!canRename(member)) return
  renameTarget.value = member
  renameValue.value = member.nick_name || ''
  renameError.value = ''
}

async function submitRename(): Promise<void> {
  const target = renameTarget.value
  const item = memberGroup.value
  if (!target || !item || renaming.value) return
  const value = renameValue.value.trim()
  if (!value) {
    renameError.value = '请填写昵称'
    return
  }
  if (value.length > 20) {
    renameError.value = '昵称最多 20 字'
    return
  }
  renaming.value = true
  renameError.value = ''
  try {
    await groupsApi.updateMember(item.group_code, target.login_id, { nick_name: value })
    renameTarget.value = null
    memberNotice.value = `「${displayName(target)}」的昵称已改为「${value}」`
    if (isSelf(target)) await auth.loadMe(true)
    await loadMembers()
    await refreshGroups()
  } catch (error) {
    renameError.value = (error as Error).message
  } finally {
    renaming.value = false
  }
}

function askMember(member: GroupMember, action: MemberAction): void {
  if (actingLoginId.value || !memberCanManage.value) return
  const labelByAction: Record<MemberAction, string> = {
    role: member.member_role === 'ADMIN' ? '降为普通成员' : '设为管理员',
    status: member.member_status === 'ACTIVE' ? '停用该成员' : '恢复该成员',
    remove: '移出好友群',
    transfer: '转让群主'
  }
  pendingMember.value = { member, action, label: labelByAction[action] }
  memberError.value = ''
  memberNotice.value = ''
}

async function runPending(): Promise<void> {
  const pending = pendingMember.value
  const item = memberGroup.value
  if (!pending || !item || actingLoginId.value) return
  const loginId = pending.member.login_id
  actingLoginId.value = loginId
  try {
    if (pending.action === 'role') {
      await groupsApi.updateMember(item.group_code, loginId, {
        member_role: pending.member.member_role === 'ADMIN' ? 'MEMBER' : 'ADMIN'
      })
      memberNotice.value = `${displayName(pending.member)} 的角色已更新`
    } else if (pending.action === 'status') {
      await groupsApi.updateMember(item.group_code, loginId, {
        member_status: pending.member.member_status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE'
      })
      memberNotice.value = `${displayName(pending.member)} 的状态已更新`
    } else if (pending.action === 'remove') {
      await groupsApi.removeMember(item.group_code, loginId)
      memberNotice.value = `已把 ${displayName(pending.member)} 移出好友群`
    } else {
      await groupsApi.transferOwner(item.group_code, loginId)
      memberNotice.value = `已把群主转让给 ${displayName(pending.member)}`
    }
    pendingMember.value = null
    await loadMembers()
    await refreshGroups()
  } catch (error) {
    memberError.value = (error as Error).message
  } finally {
    actingLoginId.value = ''
  }
}

onMounted(load)
</script>

<template>
  <div class="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6 sm:py-8">
    <header class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p class="text-[10px] tracking-[0.28em] text-gold-400/70">FRIENDS GROUP</p>
        <h1 class="mt-1 text-2xl font-semibold text-cream-100">我的好友群</h1>
        <p class="mt-1 text-[13px] text-ink-300/70">
          选一个群进大厅；跨群客队凭 6 位邀请码进桌，不进群成员列表。
        </p>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          class="btn-ghost flex items-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
          :disabled="group.loading"
          @click="load"
        >
          <RefreshCw class="h-3.5 w-3.5" :class="group.loading ? 'animate-spin' : ''" />
          刷新
        </button>
        <button
          type="button"
          class="btn-gold flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-[13px] font-medium"
          @click="openCreate"
        >
          <Plus class="h-4 w-4" />
          创建好友群
        </button>
      </div>
    </header>

    <p
      v-if="loadError"
      class="mt-4 rounded-xl border border-vermilion-500/35 bg-vermilion-500/10 px-3 py-2 text-[13px] text-vermilion-400"
      role="alert"
    >
      {{ loadError }}
    </p>

    <!-- 空状态（05 §4.2） -->
    <div
      v-if="!group.loading && !group.groups.length"
      class="felt-panel mt-6 flex flex-col items-center gap-3 rounded-2xl px-6 py-14 text-center shadow-table"
    >
      <span class="flex h-14 w-14 items-center justify-center rounded-2xl bg-gold-400/12">
        <Users class="h-7 w-7 text-gold-300" />
      </span>
      <h2 class="text-lg font-semibold text-cream-100">先建一个好友群，再拉朋友开桌</h2>
      <p class="max-w-sm text-[13px] leading-relaxed text-ink-300/70">
        群主按手机号添加成员；建好后把群里的朋友拉进来，就能开牌桌了。
      </p>
      <button
        type="button"
        class="btn-gold mt-1 flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
        @click="openCreate"
      >
        <Plus class="h-4 w-4" />
        创建好友群
      </button>
    </div>

    <!-- 群卡片网格 -->
    <div v-else class="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      <article
        v-for="item in group.groups"
        :key="item.group_code"
        class="glass flex flex-col gap-3 rounded-2xl p-4 transition hover:border-gold-400/35"
        :class="item.group_code === group.currentGroupCode ? 'border-gold-400/40' : ''"
      >
        <div class="flex items-start gap-2">
          <span
            class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-group/25 text-base font-semibold text-cream-100"
          >
            {{ (item.group_name || '群').slice(0, 1) }}
          </span>
          <div class="min-w-0 flex-1">
            <h2 class="truncate text-[15px] font-semibold text-cream-100">{{ item.group_name }}</h2>
            <p class="mt-0.5 truncate text-[11px] text-ink-300/55">{{ item.group_code }}</p>
          </div>
          <span
            class="shrink-0 rounded-full border px-2 py-0.5 text-[10px]"
            :class="
              item.my_role === 'OWNER'
                ? 'border-gold-400/60 bg-gold-400/15 text-gold-300'
                : item.my_role === 'ADMIN'
                  ? 'border-group/50 bg-group/15 text-cream-100'
                  : 'border-cream-100/15 bg-cream-100/5 text-ink-300/80'
            "
          >
            {{ ROLE_TEXT[item.my_role] || item.my_role }}
          </span>
        </div>

        <dl class="grid grid-cols-2 gap-2 text-[11px]">
          <div class="rounded-lg bg-felt-950/35 px-2 py-1.5">
            <dt class="text-ink-300/50">成员</dt>
            <dd class="mt-0.5 font-num text-[15px] text-cream-100">{{ item.member_count }}</dd>
          </div>
          <div class="rounded-lg bg-felt-950/35 px-2 py-1.5">
            <dt class="text-ink-300/50">默认玩法族</dt>
            <dd class="mt-0.5 truncate text-[12px] text-cream-100">
              {{ familyName(item.default_rule_family_code) }}
            </dd>
          </div>
          <div class="col-span-2 rounded-lg bg-felt-950/35 px-2 py-1.5">
            <dt class="text-ink-300/50">默认皮肤</dt>
            <dd class="mt-0.5 truncate text-[12px] text-cream-100">
              {{ item.default_skin_code || '未设置' }}
            </dd>
          </div>
        </dl>

        <div class="mt-auto flex gap-2">
          <button
            type="button"
            class="btn-ghost flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
            :disabled="enteringCode === item.group_code"
            @click="enter(item.group_code)"
          >
            <Loader2
              v-if="enteringCode === item.group_code"
              class="h-3.5 w-3.5 animate-spin"
            />
            <template v-else>
              {{ item.group_code === group.currentGroupCode ? '进入大厅' : '切换并进入' }}
              <ArrowRight class="h-3.5 w-3.5" />
            </template>
          </button>
          <button
            type="button"
            class="btn-ghost flex items-center gap-1 rounded-xl px-2.5 py-2 text-[12px]"
            @click="openMembers(item)"
          >
            <Users class="h-3.5 w-3.5" />
            成员
          </button>
          <button
            v-if="canManage(item)"
            type="button"
            class="btn-ghost flex items-center gap-1 rounded-xl px-2.5 py-2 text-[12px]"
            @click="openEdit(item)"
          >
            <Edit3 class="h-3.5 w-3.5" />
            设置
          </button>
        </div>
      </article>

      <!-- 创建卡 -->
      <button
        type="button"
        class="flex min-h-[168px] flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-gold-400/30 bg-gold-400/[0.04] p-4 text-center transition hover:border-gold-400/60 hover:bg-gold-400/[0.08]"
        @click="openCreate"
      >
        <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-gold-400/15">
          <Plus class="h-5 w-5 text-gold-300" />
        </span>
        <span class="text-[13px] text-cream-100">创建好友群</span>
        <span class="text-[11px] text-ink-300/55">名称 + 编码（可自动生成）</span>
      </button>
    </div>

    <ModalShell
      :open="createOpen"
      title="创建好友群"
      subtitle="创建者自动成为群主；成员由群主/管理员按手机号添加，不做申请加入。"
      max-width="max-w-md"
      :close-on-backdrop="!creating"
      @close="createOpen = false"
    >
      <div class="space-y-3">
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">好友群名称</span>
          <input
            v-model="createName"
            type="text"
            maxlength="64"
            class="field"
            placeholder="例如：周末牌局"
            :disabled="creating"
          />
          <span v-if="nameError" class="mt-1 block text-[12px] text-vermilion-400">
            {{ nameError }}
          </span>
        </label>

        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">群编码（可选）</span>
          <input
            v-model.trim="createCode"
            type="text"
            maxlength="32"
            class="field font-num tracking-[0.08em]"
            placeholder="留空由服务端生成"
            :disabled="creating"
          />
          <span v-if="codeError" class="mt-1 block text-[12px] text-vermilion-400">
            {{ codeError }}
          </span>
          <span v-else class="mt-1 block text-[11px] text-ink-300/50">
            小写字母、数字与下划线，2–32 位
          </span>
        </label>

        <p v-if="createError" class="text-[12px] text-vermilion-400" role="alert">
          {{ createError }}
        </p>
      </div>

      <template #footer>
        <div class="flex items-center justify-end gap-2 pb-2">
          <button
            type="button"
            class="btn-ghost rounded-xl px-4 py-2 text-sm"
            :disabled="creating"
            @click="createOpen = false"
          >
            取消
          </button>
          <button
            type="button"
            class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
            :disabled="!canCreate"
            @click="submitCreate"
          >
            <Loader2 v-if="creating" class="h-4 w-4 animate-spin" />
            创建并进入
          </button>
        </div>
      </template>
    </ModalShell>

    <!-- 群资料编辑（仅群主/管理员） -->
    <ModalShell
      :open="!!editGroup"
      title="群资料设置"
      :subtitle="editGroup?.group_name"
      max-width="max-w-md"
      :close-on-backdrop="!savingEdit"
      @close="editGroup = null"
    >
      <div class="space-y-4">
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">好友群名称</span>
          <input
            v-model="editName"
            type="text"
            maxlength="64"
            class="field"
            placeholder="例如：周末牌局"
            :disabled="savingEdit"
          />
          <span v-if="editNameError" class="mt-1 block text-[12px] text-vermilion-400">
            {{ editNameError }}
          </span>
        </label>

        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">默认玩法族</span>
          <select v-model="editFamily" class="field" :disabled="savingEdit">
            <option v-if="!editGroup?.default_rule_family_code" value="">未设置</option>
            <option
              v-for="family in rules.readyFamilies"
              :key="family.rule_family_code"
              :value="family.rule_family_code"
            >
              {{ family.rule_family_name }}
            </option>
          </select>
        </label>

        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">默认皮肤</span>
          <select v-model="editSkin" class="field" :disabled="savingEdit">
            <option v-for="code in skinOptions" :key="code" :value="code">{{ code }}</option>
          </select>
          <span class="mt-1 block text-[11px] text-ink-300/50">
            只列出本群可用皮肤；修改只影响之后开的桌。
          </span>
        </label>

        <p v-if="editError" class="text-[12px] text-vermilion-400" role="alert">
          {{ editError }}
        </p>
        <p v-if="editNotice" class="text-[12px] text-gold-300" role="status">
          {{ editNotice }}
        </p>
      </div>

      <template #footer>
        <div class="flex items-center justify-end gap-2 pb-2">
          <button
            type="button"
            class="btn-ghost rounded-xl px-4 py-2 text-sm"
            :disabled="savingEdit"
            @click="editGroup = null"
          >
            取消
          </button>
          <button
            type="button"
            class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
            :disabled="!!editNameError || savingEdit"
            @click="submitEdit"
          >
            <Loader2 v-if="savingEdit" class="h-4 w-4 animate-spin" />
            保存
          </button>
        </div>
      </template>
    </ModalShell>

    <!-- 成员管理：参照 majiang 家庭成员页，名单所有人可见，写操作限群主/管理员 -->
    <ModalShell
      :open="!!memberGroup"
      title="好友群成员"
      :subtitle="memberGroup?.group_name"
      max-width="max-w-2xl"
      @close="memberGroup = null"
    >
      <div v-if="memberCanManage" class="rounded-xl border border-gold-400/20 bg-felt-950/35 p-3">
        <p class="text-[12px] font-medium text-cream-100">按登录号添加成员</p>
        <div class="mt-2 flex flex-col gap-2 sm:flex-row">
          <input
            v-model.trim="addLoginId"
            type="tel"
            inputmode="numeric"
            maxlength="11"
            class="field flex-1 font-num"
            placeholder="朋友的 11 位手机号"
            :disabled="addingMember"
          />
          <select v-model="addRole" class="field sm:w-28" :disabled="addingMember">
            <option value="MEMBER">成员</option>
            <option value="ADMIN">管理员</option>
          </select>
          <button
            type="button"
            class="btn-gold flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-[13px]"
            :disabled="addingMember || !PHONE_PATTERN.test(addLoginId)"
            @click="submitAddMember"
          >
            <Loader2 v-if="addingMember" class="h-3.5 w-3.5 animate-spin" />
            <UserPlus v-else class="h-3.5 w-3.5" />
            添加
          </button>
        </div>
      </div>
      <p v-else class="rounded-xl bg-felt-950/35 px-3 py-2 text-[12px] text-ink-300/70">
        只有群主/管理员可以添加或管理成员。
      </p>

      <p v-if="memberError" class="mt-3 text-[12px] text-vermilion-400" role="alert">
        {{ memberError }}
      </p>
      <p v-if="memberNotice" class="mt-3 text-[12px] text-gold-300" role="status">
        {{ memberNotice }}
      </p>

      <div v-if="membersLoading" class="mt-4 flex items-center gap-2 text-[13px] text-ink-300/70">
        <Loader2 class="h-4 w-4 animate-spin" />
        正在加载成员…
      </div>
      <p v-else-if="!members.length" class="mt-4 text-[13px] text-ink-300/70">
        还没有成员记录。
      </p>

      <ul v-else class="mt-4 space-y-2">
        <li
          v-for="member in sortedMembers"
          :key="member.login_id"
          class="flex flex-wrap items-center gap-2 rounded-xl border border-cream-100/10 bg-felt-950/35 px-3 py-2.5"
        >
          <span
            class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-group/20 text-[13px] font-semibold text-cream-100"
          >
            {{ displayName(member).slice(0, 1) }}
          </span>
          <div class="min-w-0 flex-1">
            <p class="truncate text-[13px] text-cream-100">
              {{ displayName(member) }}
              <span v-if="isSelf(member)" class="ml-1 text-[10px] text-ink-300/60">（我）</span>
            </p>
            <p class="truncate font-num text-[11px] text-ink-300/55">
              {{ member.login_id }} · {{ formatTime(member.joined_at) }}
            </p>
          </div>
          <span
            class="rounded-full border px-2 py-0.5 text-[10px]"
            :class="
              member.member_role === 'OWNER'
                ? 'border-gold-400/60 bg-gold-400/15 text-gold-300'
                : member.member_role === 'ADMIN'
                  ? 'border-group/50 bg-group/15 text-cream-100'
                  : 'border-cream-100/15 bg-cream-100/5 text-ink-300/80'
            "
          >
            {{ ROLE_TEXT[member.member_role] || member.member_role }}
          </span>
          <span
            class="rounded-full border px-2 py-0.5 text-[10px]"
            :class="
              member.member_status === 'ACTIVE'
                ? 'border-emerald-400/40 bg-emerald-400/10 text-emerald-300'
                : 'border-vermilion-500/40 bg-vermilion-500/10 text-vermilion-400'
            "
          >
            {{ STATUS_TEXT[member.member_status] || member.member_status }}
          </span>

          <button
            v-if="canRename(member)"
            type="button"
            class="btn-ghost flex items-center gap-1 rounded-lg px-2 py-1 text-[11px]"
            :disabled="!!actingLoginId"
            @click="openRename(member)"
          >
            <Pencil class="h-3 w-3" />
            改名
          </button>

          <template v-if="memberCanManage && member.member_role !== 'OWNER'">
            <button
              type="button"
              class="btn-ghost flex items-center gap-1 rounded-lg px-2 py-1 text-[11px]"
              :disabled="!!actingLoginId"
              @click="askMember(member, 'role')"
            >
              <ShieldCheck class="h-3 w-3" />
              {{ member.member_role === 'ADMIN' ? '降为成员' : '设管理员' }}
            </button>
            <button
              type="button"
              class="btn-ghost flex items-center gap-1 rounded-lg px-2 py-1 text-[11px]"
              :disabled="!!actingLoginId"
              @click="askMember(member, 'status')"
            >
              <Check v-if="member.member_status !== 'ACTIVE'" class="h-3 w-3" />
              <Ban v-else class="h-3 w-3" />
              {{ member.member_status === 'ACTIVE' ? '停用' : '恢复' }}
            </button>
            <button
              v-if="memberIsOwner && member.member_status === 'ACTIVE'"
              type="button"
              class="btn-ghost flex items-center gap-1 rounded-lg px-2 py-1 text-[11px]"
              :disabled="!!actingLoginId"
              @click="askMember(member, 'transfer')"
            >
              <Crown class="h-3 w-3" />
              转让群主
            </button>
            <button
              type="button"
              class="btn-danger-ghost flex items-center gap-1 rounded-lg px-2 py-1 text-[11px]"
              :disabled="!!actingLoginId"
              @click="askMember(member, 'remove')"
            >
              <Trash2 class="h-3 w-3" />
              移出
            </button>
          </template>
        </li>
      </ul>

      <div
        v-if="pendingMember"
        class="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-gold-400/30 bg-gold-400/[0.07] px-3 py-2.5"
        role="alertdialog"
      >
        <span class="flex-1 text-[12px] text-cream-100">
          确认{{ pendingMember.label }}「{{ displayName(pendingMember.member) }}」？
        </span>
        <button
          type="button"
          class="btn-ghost rounded-lg px-3 py-1.5 text-[12px]"
          :disabled="!!actingLoginId"
          @click="pendingMember = null"
        >
          取消
        </button>
        <button
          type="button"
          class="btn-gold flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px]"
          :disabled="!!actingLoginId"
          @click="runPending"
        >
          <Loader2 v-if="actingLoginId" class="h-3.5 w-3.5 animate-spin" />
          确认
        </button>
      </div>
    </ModalShell>

    <!-- 成员改名（参照 majiang：群主/管理员代改，群主昵称仅本人可改） -->
    <ModalShell
      :open="!!renameTarget"
      title="修改昵称"
      subtitle="昵称以群内档案为准，最多 20 字。"
      max-width="max-w-sm"
      :close-on-backdrop="!renaming"
      @close="renameTarget = null"
    >
      <div class="space-y-3">
        <label class="block">
          <span class="mb-1 block text-[12px] text-ink-300/80">
            {{ renameTarget?.nick_name || renameTarget?.login_id }}
          </span>
          <input
            v-model="renameValue"
            type="text"
            maxlength="20"
            class="field"
            placeholder="填写新昵称"
            :disabled="renaming"
            @keyup.enter="submitRename"
          />
        </label>
        <p v-if="renameError" class="text-[12px] text-vermilion-400" role="alert">
          {{ renameError }}
        </p>
      </div>

      <template #footer>
        <div class="flex items-center justify-end gap-2 pb-2">
          <button
            type="button"
            class="btn-ghost rounded-xl px-4 py-2 text-sm"
            :disabled="renaming"
            @click="renameTarget = null"
          >
            取消
          </button>
          <button
            type="button"
            class="btn-gold flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-medium"
            :disabled="renaming"
            @click="submitRename"
          >
            <Loader2 v-if="renaming" class="h-4 w-4 animate-spin" />
            保存
          </button>
        </div>
      </template>
    </ModalShell>
  </div>
</template>
