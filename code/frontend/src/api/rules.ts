/** 玩法族与规则模板（04 §5）；族能力只透传，不在前端解释 */

import { api } from './http'
import type { RuleFamily, RuleSnapshot, RuleTemplate } from '../types'

export function listFamilies(): Promise<{ families: RuleFamily[] }> {
  return api.get<{ families: RuleFamily[] }>('/rules/families')
}

export function listTemplates(groupCode: string, familyCode = ''): Promise<{ templates: RuleTemplate[] }> {
  const query = new URLSearchParams()
  if (groupCode) query.set('group_code', groupCode)
  if (familyCode) query.set('rule_family_code', familyCode)
  const suffix = query.toString()
  return api.get<{ templates: RuleTemplate[] }>(`/rules/templates${suffix ? `?${suffix}` : ''}`)
}

export function updateTemplate(
  templateId: number,
  payload: { template_name?: string; description?: string; config?: Record<string, unknown> }
): Promise<{ template: RuleTemplate }> {
  return api.patch<{ template: RuleTemplate }>(`/rules/templates/${templateId}`, payload)
}

export function copyTemplate(
  templateId: number,
  payload: { group_code: string; template_name?: string }
): Promise<{ template: RuleTemplate }> {
  return api.post<{ template: RuleTemplate }>(`/rules/templates/${templateId}/copy`, payload)
}

export function previewSnapshot(
  templateId: number,
  turnTimeout?: { enabled: boolean; seconds: number }
): Promise<{ rule_snapshot: RuleSnapshot }> {
  return api.post<{ rule_snapshot: RuleSnapshot }>(`/rules/templates/${templateId}/snapshot`, {
    turn_timeout: turnTimeout
  })
}
