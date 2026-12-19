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

/** 04 §3 的群成员形状（列表与单个写操作共用） */
export interface GroupMember {
  login_id: string
  nick_name: string
  member_role: MemberRole
  member_status: 'ACTIVE' | 'DISABLED' | 'LEFT' | string
  joined_at: string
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
export interface HistoryFamilyStat {
  rule_family_code: string
  rule_family_name: string
  games: number
  wins: number
  win_rate: number
  total_score: number
  win_count: number
}

export interface HistoryStats {
  my_games?: number
  my_wins?: number
  win_rate?: number
  recent_win?: string
  group_games?: number
  families?: HistoryFamilyStat[]
  [key: string]: unknown
}

/** 04 §7 的 game 形状（列表项与详情共用） */
export interface HistoryGame {
  rec_id: number
  room_code: string
  group_code: string
  group_name: string
  rule_family_code: string
  rule_family_name: string
  game_status: string
  started_at: string
  ended_at: string
  round_count: number
  player_count: number
  /** `scope=group` 里表示「我参与过」（详情仅参与者可看） */
  is_mine: boolean
  /** 客队场次（05 §4.6 角标） */
  is_guest: boolean
  my_seat: number
  my_rank: number
  my_team_no: number
  my_total_score: number
  my_win_count: number
  won: boolean
}

export interface HistoryPlayer {
  seat: number
  login_id: string
  display_name: string
  team_no: number
  is_guest: boolean
  is_me: boolean
  total_score: number
  win_count: number
  final_rank: number
}

export interface HistoryRound {
  round_no: number
  dealer_seat: number
  level_no: number
  trump_suit: string | null
  winner_team_no: number
  winner_seat: number
  /** `point`（拱猪）/ `level`（升级、掼蛋） */
  score_unit: string
  score_delta: number[]
  /** 族专属明细（抠底、亮牌、贡牌…），结构由服务端给出 */
  detail: Record<string, unknown>
  summary: string
  finished_at: string
  replay_available: boolean
  event_count: number
  seq_from: number
  seq_to: number
}

export interface RoundCursor {
  round_no: number
  replay_available: boolean
  event_count: number
  seq_from: number
  seq_to: number
}

export interface HistoryGameDetail {
  game: HistoryGame
  /** 五个键 camelCase 原样透传（03 §6.1） */
  rule_snapshot: Record<string, unknown>
  snapshot_summary: {
    snapshot_version: number
    rule_family_code: string
    template_id: number
    template_name: string
    frozen_at: string
    params: Record<string, unknown>
    seed_present: boolean
  }
  players: HistoryPlayer[]
  rounds: HistoryRound[]
  replay: {
    available: boolean
    rounds_available: number
    rounds: RoundCursor[]
  }
}

/** 04 §7 的不可变事件（回放只读，无动作入口） */
export interface ReplayEvent {
  seq: number
  seat: number | null
  action: string
  cards: string[]
  declaredWild: unknown[]
  ts: number
}

export interface ReplayPayload {
  round_no: number
  replay_available: boolean
  snapshot_version: number
  from_seq: number
  events: ReplayEvent[]
}

export interface HistoryRankingRow {
  rank: number
  login_id: string
  display_name: string
  games: number
  wins: number
  win_rate: number
  total_score: number
  win_count: number
  is_me: boolean
}

export interface HistoryRanking {
  group_code: string
  group_name: string
  rule_family_code: string
  rule_family_name: string
  /** `points`（拱猪累计分降序，分高者优）/ `winrate`（胜率 → 总级数降序） */
  sort_mode: string
  ranking: HistoryRankingRow[]
}

/* ------------------------------------------------------------------ *
 * 牌桌与 WS（04 §9）——只描述服务端可能下发的字段，不复制规则语义
 * ------------------------------------------------------------------ */

export interface WsEnvelope {
  v: number
  type: string
  seq?: number
  ts?: number
  data: Record<string, unknown>
}

export interface TurnTimeoutView {
  enabled: boolean
  seconds: number
}

/** 快照 `room` 段（04 §9.6）：比 REST 的 RoomInfo 少了 rec_id 等库字段 */
export interface RoomBrief {
  room_code: string
  room_name: string
  host_login_id: string
  group_code: string
  group_name: string
  rule_family_code: string
  rule_family_name: string
  rule_name: string
  rule_brief: {
    decks?: number
    turn_timeout?: TurnTimeoutView
    [key: string]: unknown
  }
  guest_allow?: boolean
  spectate_allow?: boolean
  seated_count?: number
  spectator_count?: number
  seat_viewer_counts?: number[]
}

export interface RevealCount {
  bright: number
  dim: number
}

/** 升级(双扣) 主牌口径（05 §4.5.2）：有主局给花色字形 + 中文名，无主局给胶囊 */
export interface TrumpView {
  mode: 'suit' | 'noTrump' | string
  no_trump: boolean
  level: number
  level_label: string
  suit: string | null
  suit_name: string
  suit_glyph: string
  level_as_trump: boolean
  trump_count: number
}

/** 升级(双扣) 抠底（07 §1.8）：只有闲家赢末轮才触发，倍率 = 末手张数 × 2 */
export interface SqueezeView {
  triggered: boolean
  score: number
  count: number
  /** 实际倍率（张数 × 2） */
  multiplier?: number
  bottom_score: number
  reason: string
}

/** 升级(双扣) 本局记分口径（服务端 `score` 段，前端只展示） */
export interface ScoreView {
  dealer_seat: number
  dealer_team: number
  level_no: number
  trump_suit: string | null
  trump_mode: string | null
  defender_points: number
  bottom_score: number | null
  squeeze: SqueezeView | null
  total: number | null
  threshold: number
  turn_timeout: TurnTimeoutView
}

/** 掼蛋逢人配口径（05 §4.5.2）：红桃级牌，永远显示原牌 */
export interface WildView {
  suit: string
  rank: number
  /** `♥10` */
  label: string
  desc: string
}

/** 掼蛋贡牌状态（07 §3.6）：`single` 单下 / `double` 双下 / `none` 不进贡 */
export interface TributePair {
  from_seat: number
  to_seat: number
  big?: boolean
}

export interface TributeView {
  mode: 'single' | 'double' | 'none' | string
  pairs: TributePair[]
  resisted: boolean
  first_lead: number | null
  reason?: string
  /** 当前环节：`tribute` 进贡 / `return` 还贡 */
  stage?: string
  /** 贡牌窗口是否还开着 */
  open?: boolean
  tributed?: Array<{ from_seat: number; to_seat: number; card: string; is_big?: boolean }>
  returned?: Array<{ from_seat: number; to_seat: number; card: string | null; skipped?: boolean }>
}

export interface SeatView {
  seat: number
  occupied?: boolean
  login_id: string | null
  display_name: string
  is_host: boolean
  is_guest: boolean
  team_no: number | null
  ready: boolean
  connected: boolean
  hand_count: number
  /** 拱猪：明亮/暗亮张数（暗亮永不泄露牌面，07 §2.5.1） */
  reveal: RevealCount
  /** 明亮牌面属于公开信息；暗亮只有计数 */
  bright_cards?: string[]
  round_score: number
  total_score: number
  spectator_count: number
  pig_count?: number
  /** 掼蛋：本局名次（1=头游 … 4=末游，0=未出完） */
  rank?: number
  /** 掼蛋：是否已进入报牌阈值 */
  report?: boolean
}

export interface LegalAction {
  action: string
  /** 本次动作涉及的牌实例 ID（服务端判定，前端只做集合比对） */
  cards?: string[]
  /** 服务端「任选 count 张」动作（如升级完全缺门垫牌）：cards 为空 + count>0 */
  count?: number
  /** 服务端允许任意选牌提交（如升级领出甩牌/完全缺门垫牌）：合法性由服务端判定 */
  open?: boolean
  /** 拱猪亮牌：bright / dim */
  mode?: string
  kind?: string
  /** 可直接展示的按钮文案（04 §9.6） */
  label: string
  [key: string]: unknown
}

export interface TrickPlay {
  seat: number
  cards: string[]
}

export interface TrickView {
  trick_no: number
  lead_seat: number | null
  lead_cards?: string[]
  is_pair?: boolean
  plays: TrickPlay[]
  /** 本墩赢家（`event.trick_settled` 带下；「上一墩 X 收 N 张」按它取名字） */
  winner_seat?: number | null
  /** 本墩赢家队伍（`event.trick_settled` / 快照 `trick` / `last_trick`） */
  winner_team_no?: number | null
  /** 本墩分值（拱猪 / 升级(双扣)） */
  points?: number
  /** 掼蛋：本轮已过牌座位（当前墩 `trick.passed` / 最近一墩 `last_trick.passed`） */
  passed?: number[]
  /** 掼蛋：接风领出座位（新一墩尚未有人出牌时有效；领出落牌后为 null） */
  relay_seat?: number | null
}

/** 摊牌区里的分牌（05 §4.5.5）：牌面 + 收到者座位 + 基础分（07 §2.3 / §1.1） */
export interface ExposedScoreCard {
  seat: number
  card: string
  /** pig / sheep / transformer / heart（拱猪）、point（双扣 5·10·K） */
  kind: string
  label: string
  points: number
}

/** 按席位摊开的已公开牌面（快照 `exposed`，05 §4.5.5）：他人手牌永不出现 */
export interface ExposedView {
  played_by_seat: string[][]
  captured_by_seat: string[][]
  played_counts: number[]
  captured_counts: number[]
  score_cards: ExposedScoreCard[]
}

export interface RevealView {
  open: boolean
  revealed_total: number
  bright_total: number
  dim_total: number
  pending_seats: number[]
  /** 已显式「不亮牌」的座位（07 §2.5，I2）；老快照可能没有该字段 */
  skipped_seats?: number[]
  allow_dim: boolean
  allow_no_reveal?: boolean
}

/** 升级(双扣)亮主窗口里的一笔公开提交（04 §9.6 `bid.bids` / `event.bid_submitted`） */
export interface BidEntry {
  seat: number
  /** `reveal_trump` / `counter_trump`（服务端动作 id） */
  action: string
  /** `reveal` / `counter` / `skip`（超时代提交也是 `skip`） */
  mode: string
  cards: string[]
  suit: string | null
  count: number
  no_trump: boolean
  /** 服务端直接给出的可展示文案（含「不亮主」） */
  label: string
}

/**
 * 升级(双扣)亮主竞拍窗口（04 §9.6，U7 快照 schema v6）。
 *
 * 只在 `PHASE_BID` 非空；`turn` 恒为 null（没有单一行动座位）。
 * 前端只展示这份服务端状态，不本地计算权重/花色/时间/庄家。
 */
export interface BidView {
  open: boolean
  seats: number[]
  /** 已提交座位（含不亮主/超时代提交） */
  submitted: number[]
  /** 尚未提交座位 */
  pending: number[]
  /** 已公开提交（按服务端收包顺序） */
  bids: BidEntry[]
  /** 整个亮主窗口共享的截止时间（epoch 秒）；限时关闭时为 null */
  deadline: number | null
}

/** `event.trump_declared`：亮主窗口关闭后服务端给出的最终定主（只发一次） */
export interface TrumpDeclarationView {
  seat: number | null
  /** `reveal` / `counter` / `flip`（无人亮主翻底） */
  mode: string
  suit: string | null
  no_trump: boolean
  cards: string[]
  level_no: number
  label: string
}

export interface MatchRank {
  seat: number
  total: number
  rank: number
}

export interface MatchView {
  round_no: number
  totals: number[]
  target_score: number
  round_limit: number
  ranking: MatchRank[]
  over: boolean
  end_reason: string | null
  /** 升级(双扣)：两队级别 / 当前庄家 / 本局级别（服务端 `session.asDict()` 透传） */
  levels?: number[]
  teams?: Array<{ team_no: number; level_no: number }>
  dealer_seat?: number
  level_no?: number
  /** 掼蛋：各队「打 A 不过」的累计次数（07 §3.7） */
  ace_fail?: number[]
  last_ranking?: number[]
}

export interface RoundResult {
  round_no: number
  score_unit: string
  score_delta: number[]
  winner_team_no?: number
  winner_seat?: number | null
  summary?: string
  match_over?: boolean
  match_end_reason?: string | null
  /** 拱猪：`detail.seats[]` 与 `detail.reveal{seat:{bright:[],dim:n}}` */
  detail?: Record<string, unknown>
}

export interface SpectateView {
  target_login_id: string
  target_seat: number | null
  viewer_count: number
  limit_per_seat: number
}

export interface ViewerCapability {
  is_host: boolean
  is_guest: boolean
  member_role: string
  can_end_game: boolean
}

export interface GameView {
  game_id: number
  round_no: number
  match: MatchView | null
  finished: boolean
}

export interface PausedView {
  paused: boolean
  by_seat: number | null
  note: string | null
}

/** `state.snapshot`（04 §9.6）；只增字段不删字段，缺字段必须能降级 */
export interface Snapshot {
  room: RoomBrief
  self_seat: number | null
  /** 服务端按入座序号判定：第 2/3 位 waiting 阶段可换座 */
  can_pick_seat?: boolean
  viewer: ViewerCapability
  spectate: SpectateView | null
  seats: SeatView[]
  status: 'waiting' | 'playing' | 'settled' | 'finished' | 'closed' | string
  round_no: number
  phase: string | null
  sub_phase: string | null
  turn: number | null
  level_no?: number
  trump_mode?: string | null
  trump_suit?: string | null
  teams?: Array<{ team_no: number; level_no: number }>
  /** 升级(双扣)：主牌口径（级牌 + 主花色 / 无主胶囊） */
  trump?: TrumpView | null
  /** 升级(双扣)：本局记分口径（庄家、闲家抓分、抠底、底分） */
  score?: ScoreView | null
  hand: string[]
  legal: { actions: LegalAction[] }
  trick: TrickView | null
  /** 最近一墩已结算的公开牌面（U3，`SNAPSHOT_SCHEMA_VERSION` = 5）；无已完成墩时为 null */
  last_trick?: TrickView | null
  /** 升级(双扣)亮主竞拍窗口（U7，`SNAPSHOT_SCHEMA_VERSION` = 6）；仅 BID 阶段非空 */
  bid?: BidView | null
  /** 按席位摊开的已公开牌面（05 §4.5.5）；老快照可能没有该字段 */
  exposed?: ExposedView | null
  bottom?: { count: number; buried: boolean; score?: number | null } | null
  /** 掼蛋：贡牌阶段状态（`mode/pairs/resisted/stage`） */
  tribute?: TributeView | null
  /** 掼蛋：逢人配口径（红桃级牌） */
  wild?: WildView | null
  reveal: RevealView | null
  /** epoch 秒；限时关闭时恒 null（04 §9.6） */
  deadline: number | null
  last_seq?: number
  /** 任务书沿用的 camelCase 同值字段（04 §9.6 注） */
  lastSeq?: number
  paused: PausedView
  result: RoundResult | null
  game?: GameView | null
  schemaVersion?: number
}

export interface ChatMessage {
  id: number
  room_id?: number
  login_id: string | null
  user_name?: string
  kind: string
  content: string
  created_at: string
}

export interface FinishedScore {
  seat: number
  name: string
  team_no: number
  total: number
  rank: number
}

export interface GameFinished {
  final: boolean
  aborted: boolean
  scores: FinishedScore[]
  reason: string | null
}

/** 04 §8 #38：皮肤摘要 + `card_key -> url`（`assets` 恒 56 条，05 §5.1） */
export interface SkinInfo {
  skin_code: string
  skin_name: string
  group_id: number
  builtin: boolean
  card_aspect: number
  is_default: boolean
  asset_count: number
  preview_url: string
  assets: Record<string, string>
}

export interface SkinList {
  skins: SkinInfo[]
  /** 整皮肤不可用时统一回退的编码（05 §5.5） */
  fallback: string
}

/** 04 §8 #39：单皮肤资源清单（带 ETag） */
export interface SkinManifest {
  skin_code: string
  card_aspect: number
  fallback: string
  assets: Record<string, string>
}
