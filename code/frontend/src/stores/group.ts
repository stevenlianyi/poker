import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as groupsApi from '../api/groups'
import { applyServerPrefs } from '../audio/soundPrefs'
import type { GroupInfo } from '../types'

export const useGroupStore = defineStore('group', () => {
  const groups = ref<GroupInfo[]>([])
  const currentGroupCode = ref('')
  const lastGroupId = ref<number | null>(null)
  const loading = ref(false)
  const loaded = ref(false)

  let loadTask: Promise<void> | null = null

  const currentGroup = computed<GroupInfo | null>(
    () => groups.value.find((item) => item.group_code === currentGroupCode.value) ?? null
  )
  const hasGroups = computed(() => groups.value.length > 0)
  const myRole = computed(() => currentGroup.value?.my_role || '')
  /** 群主/群管理员：皮肤入口与群内写操作的界面口径（05 §3） */
  const canManage = computed(() => myRole.value === 'OWNER' || myRole.value === 'ADMIN')

  function applyGroups(nextGroups: GroupInfo[], preferredCode = ''): void {
    groups.value = nextGroups

    const preferred =
      preferredCode && nextGroups.some((item) => item.group_code === preferredCode)
        ? preferredCode
        : ''

    if (preferred) {
      currentGroupCode.value = preferred
      return
    }

    if (currentGroupCode.value && nextGroups.some((g) => g.group_code === currentGroupCode.value)) {
      return
    }

    const last = nextGroups.find((item) => item.rec_id === lastGroupId.value)
    currentGroupCode.value = last?.group_code || nextGroups[0]?.group_code || ''
  }

  /** 列表 + 服务端偏好（lastGroupID）；偏好失败不阻塞列表（04 §4） */
  async function loadGroups(force = false): Promise<void> {
    if (loadTask) return loadTask
    if (loaded.value && !force) return
    loading.value = true
    loadTask = (async () => {
      const [listResult, prefResult] = await Promise.allSettled([
        groupsApi.listGroups(),
        groupsApi.getPrefs()
      ])

      if (listResult.status === 'rejected') {
        loading.value = false
        loadTask = null
        throw listResult.reason
      }

      if (prefResult.status === 'fulfilled') {
        lastGroupId.value = prefResult.value.prefs.last_group_id ?? null
        // 08 §5：服务端音效偏好覆盖本地缓存（缺字段保留本地值）
        applyServerPrefs(prefResult.value.prefs)
      }

      applyGroups(listResult.value.groups, currentGroupCode.value)
      loaded.value = true
      loading.value = false
      loadTask = null
    })()
    return loadTask
  }

  async function switchTo(groupCode: string): Promise<void> {
    const target = groups.value.find((item) => item.group_code === groupCode)
    if (!target) return
    currentGroupCode.value = target.group_code
    lastGroupId.value = target.rec_id
    try {
      await groupsApi.updatePrefs({ last_group_id: target.rec_id })
    } catch {
      // 偏好只影响下次登录默认群；失败不拦当前切换
    }
  }

  async function create(groupName: string, groupCode = ''): Promise<GroupInfo> {
    const result = await groupsApi.createGroup({ group_name: groupName, group_code: groupCode })
    await loadGroups(true)
    await switchTo(result.group.group_code)
    return result.group
  }

  function reset(): void {
    groups.value = []
    currentGroupCode.value = ''
    lastGroupId.value = null
    loaded.value = false
    loadTask = null
  }

  return {
    groups,
    currentGroupCode,
    lastGroupId,
    loading,
    loaded,
    currentGroup,
    hasGroups,
    myRole,
    canManage,
    loadGroups,
    switchTo,
    create,
    reset
  }
})
