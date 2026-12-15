/**
 * plan/08 §3/§5 的事件 → 音效唯一接线点。
 *
 * `mapEventToSounds()` 是纯函数：只读服务端下发的字段，不做本地规则推断；
 * 所有声音都等服务端事件，不在本地预播放自己的操作。
 */
import { audioManager } from './audioManager'
import { soundPrefs } from './soundPrefs'
import { SOUND_SPECS, type SoundCue, type SoundKey } from './soundKeys'
import { VOICE_BY_KEY, voiceForPlay } from './voiceMap'

const PLAY_KINDS = new Set([
  'single', 'pair', 'follow', 'tractor', 'triple', 'triple_with_one',
  'triple_with_pair', 'four_with_two'
])
const COMBO_KINDS = new Set(['straight', 'straight_flush', 'consecutive_pairs', 'steel_plate'])
/** 05 §4.8：聊天聚焦时静音「出牌提示」与聊天提示，不影响结算等关键反馈 */
const CHAT_FOCUS_MUTED: ReadonlySet<SoundKey> = new Set([
  'play', 'sweep', 'combo', 'bomb', 'big_bomb', 'wild', 'pass', 'chat'
])
/** 08 §3.1 明确静默；其余未列出的 event.* 也一律不发声 */
const SILENT_TYPES = new Set([
  'state.snapshot', 'state.delta', 'state.resync', 'room.welcome', 'pong', 'error',
  'event.ready_changed', 'event.seat_changed', 'event.phase_changed',
  'event.spectate_changed', 'event.room_closed', 'event.game_started',
  'event.reveal_opened', 'event.reveal_closed', 'event.bottom_buried',
  'event.dealer_changed', 'event.tribute_opened', 'event.bid_submitted'
])

/** 一局只播一次 settled（多赢家不叠加）；resetGameSounds() 清空 */
let settledRoundKey = ''

function obj(data: unknown): Record<string, unknown> {
  return data && typeof data === 'object' ? (data as Record<string, unknown>) : {}
}

/**
 * 纯函数：服务端事件 → 音效键列表。
 *
 * 不读 DOM、不读偏好、不读音频内核；同一入参恒得同一结果。
 * `selfSeat=null`（观战）时自身限定键永不触发。
 */
export function mapEventToSounds(type: string, data: unknown, selfSeat: number | null): SoundCue[] {
  if (SILENT_TYPES.has(type)) return []
  const raw = obj(data)

  switch (type) {
    case 'event.dealt':
      return [{ key: 'deal' }]

    case 'event.turn_changed': {
      if (selfSeat === null) return []
      if (Number(raw.seat) !== selfSeat) return []
      if (raw.phase !== 'play') return []
      return [{ key: 'turn' }]
    }

    case 'event.played': {
      const pattern = obj(raw.pattern)
      const kind = String(pattern.kind ?? raw.kind ?? '')
      const count = Number(pattern.count ?? raw.count ?? 0)
      const isBomb = pattern.is_bomb === true || raw.is_bomb === true
      const cues: SoundCue[] = []

      if (kind === 'joker_bomb') {
        cues.push({ key: 'big_bomb' })
      } else if (kind === 'bomb' || isBomb) {
        // 08 §3：4–5 张 bomb，>=6 张或王炸走 big_bomb
        cues.push({ key: count >= 6 ? 'big_bomb' : 'bomb' })
      } else if (kind === 'throw') {
        cues.push({ key: 'sweep' })
      } else if (COMBO_KINDS.has(kind)) {
        cues.push({ key: 'combo' })
      } else if (PLAY_KINDS.has(kind)) {
        cues.push({ key: 'play' })
      }

      // 逢人配：服务端解析后的 declared_wild 非空才响，前端不推断牌型
      const wild = raw.declared_wild
      if (Array.isArray(wild) ? wild.length > 0 : Boolean(wild)) cues.push({ key: 'wild' })
      return cues
    }

    case 'event.passed':
      return [{ key: 'pass' }]

    case 'event.trick_settled': {
      const cues: SoundCue[] = []
      if (raw.winner_seat !== null && raw.winner_seat !== undefined) cues.push({ key: 'trick' })
      // 拱猪收猪(points<0)走 score_loss，收羊(points>0)走 score_gain
      const points = Number(raw.points ?? 0)
      if (points > 0) cues.push({ key: 'score_gain' })
      else if (points < 0) cues.push({ key: 'score_loss' })
      return cues
    }

    case 'event.round_settled':
      return [{ key: 'settled' }]

    case 'event.game_finished':
      return raw.final === true ? [{ key: 'match_over' }] : []

    case 'event.auto_action':
      return [{ key: 'auto' }]

    case 'chat.message':
      // 系统播报（login_id=null）不发声，避免与规则事件重复
      return raw.login_id ? [{ key: 'chat' }] : []

    case 'event.bid_opened':
      return [{ key: 'bid' }]

    case 'event.trump_declared':
      if (raw.mode === 'counter') return [{ key: 'counter' }]
      if (raw.mode === 'reveal') return [{ key: 'trump' }]
      return []

    case 'event.bottom_revealed':
      return [{ key: 'bottom', gain: Number(raw.squeeze_score ?? 0) > 0 ? 1.25 : 1 }]

    case 'event.revealed':
    case 'event.reveal_forced':
      // 逼亮按明亮处理（08 §3）
      return [{ key: raw.mode === 'dim' && type === 'event.revealed' ? 'reveal_dim' : 'reveal_bright' }]

    case 'event.tributed':
    case 'event.returned':
      return [{ key: 'tribute' }]

    case 'event.tribute_resisted':
      return [{ key: 'anti_tribute' }]

    case 'event.ace_result':
      return raw.passed === true ? [{ key: 'ace' }] : []

    default:
      return []
  }
}

function chatPanelFocused(): boolean {
  if (typeof document === 'undefined') return false
  const active = document.activeElement
  if (!(active instanceof HTMLElement)) return false
  return Boolean(active.closest('[data-chat-panel]'))
}

function playCues(type: string, data: unknown, cues: SoundCue[]): void {
  if (!soundPrefs.enabled || soundPrefs.volume <= 0) return
  const focused = chatPanelFocused()
  const chatAllowed = soundPrefs.chat

  // 出牌：服务端已给牌型与牌面，优先朗读报牌人声；一次事件只出一声，避免人声叠音
  if (type === 'event.played') {
    const raw = obj(data)
    const pattern = obj(raw.pattern)
    const cards = Array.isArray(raw.cards) ? (raw.cards as string[]) : []
    const voiceId = voiceForPlay(String(pattern.kind ?? raw.kind ?? ''), cards)
    if (voiceId) {
      if (focused && cues.some((cue) => CHAT_FOCUS_MUTED.has(cue.key))) return
      audioManager.playVoice(voiceId, {
        gain: cues[0]?.gain ?? 1,
        priority: cues[0] ? SOUND_SPECS[cues[0].key].priority : 3,
        chatAllowed
      })
      return
    }
  }

  for (const cue of cues) {
    if (focused && CHAT_FOCUS_MUTED.has(cue.key)) continue
    const voiceId = VOICE_BY_KEY[cue.key]
    const priority = SOUND_SPECS[cue.key].priority
    if (voiceId) {
      audioManager.playVoice(voiceId, { gain: cue.gain ?? 1, priority, chatAllowed })
    } else {
      // chat / trick / score_* / auto / reveal_* 无中性人声，保留合成音兜底
      audioManager.play(cue.key, { gain: cue.gain ?? 1, chatAllowed })
    }
  }
}

/** 处理 `event.*` 增量事件；silence/snapshot/delta 路径不得走到这里 */
export function handleSoundEvent(type: string, data: unknown, selfSeat: number | null): void {
  if (type === 'event.round_settled') {
    const roundKey = String(obj(data).round_no ?? '')
    if (roundKey && roundKey === settledRoundKey) return
    if (roundKey) settledRoundKey = roundKey
  }
  playCues(type, data, mapEventToSounds(type, data, selfSeat))
}

/** 处理非事件类消息：目前只有 chat.message 出声（无人声，走合成音） */
export function handleSoundMessage(type: string, data: unknown): void {
  if (type !== 'chat.message') return
  playCues(type, data, mapEventToSounds(type, data, null))
}

/** 音效面板试听：有人声则用报牌/事件人声，否则试听合成音 */
export function previewSoundKey(key: SoundKey): void {
  const voiceId = key === 'play'
    ? voiceForPlay('single', ['SA#0'])
    : VOICE_BY_KEY[key]
  if (voiceId) audioManager.previewVoice(voiceId, SOUND_SPECS[key].priority)
  else audioManager.preview(key)
}

/** 进桌/离桌时清空局内去重状态，避免跨房间误丢音 */
export function resetGameSounds(): void {
  settledRoundKey = ''
  audioManager.resetLimits()
}
