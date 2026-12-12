/**
 * 与 04-协议设计.md 对齐的前端类型。
 *
 * 字段一律 snake_case；快照的五个键保持 camelCase（04 §1 唯一例外）。
 * 服务端是唯一权威：这里只描述「可能出现的字段」，不复制规则语义。
 */

export type Role = 'admin' | 'member'
export type MemberRole = 'OWNER' | 'ADMIN' | 'MEMBER'

export interface UserInfo {
  login_id: string
  nick_name: string
  avatar_id: string
  role_name: string
  role: Role
  active_flag: string
}

export interface AuthSession {
  token: string
  user: UserInfo
}

export interface AuthOptions {
  register_enabled: boolean
  password_reset_enabled: boolean
  verify_code_cooldown_seconds: number
}

export interface GroupInfo {
  rec_id: number
  group_code: string
  group_name: string
  owner_login_id: string
  default_rule_family_code: string
  default_skin_code: string
  group_status: string
  member_count: number
  my_role: MemberRole
}

export interface GroupViewer {
  group_id: number
  group_code: string
  member_role: MemberRole
  can_manage: boolean
}

export interface UserPrefs {
  last_group_id: number | null
  skin_code: string
  sound_enabled: boolean
  sound_volume: number
  chat_sound: boolean
  card_sort_mode: string
}

/** 03 §2.3 capability.params 的单项：类型由服务端声明，前端只按它渲染 */
export interface RuleParam {
  key: string
  type: 'int' | 'bool' | 'string' | 'object' | string
  default?: unknown
  allowed?: Array<number | string>
  min?: number
  max?: number
  label?: string
}

export interface RuleCapability {
  decks?: { allowed?: number[]; default?: number; jokers?: string }
  players?: { allowed?: number[]; default?: number }
  patterns?: Array<{ id: string; name: string; requires?: Record<string, unknown> }>
  actions?: string[]
  params?: RuleParam[]
  switches?: string[]
  scoring?: Record<string, unknown>
}

export interface RuleFamily {
  rule_family_code: string
  rule_family_name: string
  deck_set_code: string
  status: string
  sort_order: number
  ready: boolean
  capability: RuleCapability
}

export interface RuleTemplate {
  rec_id: number
  template_code: string
  rule_family_code: string
  group_id: number
  template_name: string
  description: string
  preset: boolean
  owner_login_id: string | null
  active: boolean
  config: Record<string, unknown>
  created_at: string
  updated_at: string
}

/** 03 §6.1：五个键名保持 camelCase，原样透传 */
export interface RuleSnapshot {
  snapshotVersion: number
  ruleFamilyCode: string
  templateID: number
  templateName: string
  params: Record<string, unknown>
  frozenAt: string
}

export interface RoomInfo {
  rec_id: number
  room_code: string
  room_name: string
  group_code: string
  group_name: string
  host_login_id: string
  host_name: string
  rule_family_code: string
  rule_family_name: string
  template_id: number | null
  template_name: string
  rule_snapshot: Record<string, unknown>
  guest_allow: boolean
  spectate_allow: boolean
  room_status: 'OPEN' | 'PLAYING' | 'CLOSED' | string
  seated_count: number
  spectator_count: number
  created_at: string
  closed_at: string | null
}

export interface RoomJoin {
  can_join: boolean
  can_spectate: boolean
  is_member: boolean
  need_guest_allow: boolean
  message: string
  deny_code: string | null
  seated_count: number
  spectator_count: number
  spectate_limit_per_seat: number
  seat_viewer_counts: number[]
}

export interface HealthInfo {
  ok: boolean
  version: string
  time: string
  db?: { ok: boolean; [key: string]: unknown }
  account_service?: { ok: boolean; [key: string]: unknown }
  rooms?: { active: number; playing: number }
  uptime_seconds: number
}

/** S12 落地；S7 只读它做统计条，缺字段一律显示「—」 */
export interface HistoryStats {
  group_games?: number
  my_games?: number
  recent_win?: string | number
  [key: string]: unknown
}
