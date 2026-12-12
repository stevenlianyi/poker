import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import * as rulesApi from '../api/rules'
import type { RuleFamily, RuleSnapshot, RuleTemplate } from '../types'

export const useRulesStore = defineStore('rules', () => {
  const families = ref<RuleFamily[]>([])
  const familiesLoaded = ref(false)
  const loadingFamilies = ref(false)

  /** key = `${groupCode}|${familyCode}` */
  const templates = ref<Record<string, RuleTemplate[]>>({})
  const loadingKey = ref('')

  let familyTask: Promise<void> | null = null

  const readyFamilies = computed(() => families.value.filter((item) => item.ready))

  function cacheKey(groupCode: string, familyCode: string): string {
    return `${groupCode}|${familyCode}`
  }

  function familyByCode(code: string): RuleFamily | null {
    return families.value.find((item) => item.rule_family_code === code) ?? null
  }

  function templatesOf(groupCode: string, familyCode: string): RuleTemplate[] {
    return templates.value[cacheKey(groupCode, familyCode)] ?? []
  }

  async function loadFamilies(force = false): Promise<void> {
    if (familyTask) return familyTask
    if (familiesLoaded.value && !force) return
    loadingFamilies.value = true
    familyTask = rulesApi
      .listFamilies()
      .then((result) => {
        families.value = [...result.families].sort((a, b) => a.sort_order - b.sort_order)
        familiesLoaded.value = true
      })
      .finally(() => {
        loadingFamilies.value = false
        familyTask = null
      })
    return familyTask
  }

  async function loadTemplates(
    groupCode: string,
    familyCode: string,
    force = false
  ): Promise<RuleTemplate[]> {
    const key = cacheKey(groupCode, familyCode)
    if (!force && templates.value[key]) return templates.value[key]
    loadingKey.value = key
    try {
      const result = await rulesApi.listTemplates(groupCode, familyCode)
      const list = result.templates.filter((item) => item.rule_family_code === familyCode)
      templates.value[key] = list
      return list
    } finally {
      if (loadingKey.value === key) loadingKey.value = ''
    }
  }

  async function saveTemplate(
    groupCode: string,
    template: RuleTemplate,
    payload: { template_name?: string; description?: string; config?: Record<string, unknown> }
  ): Promise<RuleTemplate> {
    const result = await rulesApi.updateTemplate(template.rec_id, payload)
    templates.value[cacheKey(groupCode, template.rule_family_code)] = (
      templates.value[cacheKey(groupCode, template.rule_family_code)] ?? []
    ).map((item) => (item.rec_id === template.rec_id ? result.template : item))
    return result.template
  }

  async function copyTemplate(
    groupCode: string,
    template: RuleTemplate,
    templateName: string
  ): Promise<RuleTemplate> {
    const result = await rulesApi.copyTemplate(template.rec_id, {
      group_code: groupCode,
      template_name: templateName
    })
    await loadTemplates(groupCode, template.rule_family_code, true)
    return result.template
  }

  async function previewSnapshot(
    templateId: number,
    turnTimeout?: { enabled: boolean; seconds: number }
  ): Promise<RuleSnapshot> {
    const result = await rulesApi.previewSnapshot(templateId, turnTimeout)
    return result.rule_snapshot
  }

  function reset(): void {
    families.value = []
    familiesLoaded.value = false
    templates.value = {}
    familyTask = null
    loadingKey.value = ''
  }

  return {
    families,
    familiesLoaded,
    loadingFamilies,
    templates,
    loadingKey,
    readyFamilies,
    familyByCode,
    templatesOf,
    loadFamilies,
    loadTemplates,
    saveTemplate,
    copyTemplate,
    previewSnapshot,
    reset
  }
})
