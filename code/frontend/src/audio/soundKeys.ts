/**
 * plan/08 §3 的权威映射：音效键 → 文件、基础音量、优先级、是否受聊天开关控制。
 *
 * 只做 SFX：没有 BGM、没有报牌人声、没有牌型本地推断。
 * 键与 `public/audio/sfx/<key>.mp3` 一一对应；新增/替换素材只改本文件与 08。
 */

/** 25 个音效键（08 §3） */
export type SoundKey =
  | 'deal'
  | 'turn'
  | 'play'
  | 'sweep'
  | 'combo'
  | 'bomb'
  | 'big_bomb'
  | 'wild'
  | 'pass'
  | 'trick'
  | 'score_gain'
  | 'score_loss'
  | 'settled'
  | 'match_over'
  | 'auto'
  | 'chat'
  | 'bid'
  | 'trump'
  | 'counter'
  | 'bottom'
  | 'reveal_bright'
  | 'reveal_dim'
  | 'tribute'
  | 'anti_tribute'
  | 'ace'

/** 0=P0 … 4=P4，数值越小越重要（08 §3、§4） */
export type SoundPriority = 0 | 1 | 2 | 3 | 4

export interface SoundSpec {
  key: SoundKey
  /** 资源文件名（在 `audio/sfx/` 下，与键同名） */
  file: string
  /** 基础音量 0–100（08 §3「默认音量」） */
  volume: number
  priority: SoundPriority
  /** 受 chatSoundFlag 控制（只有 `chat` 为 true） */
  chatGated: boolean
}

export const SOUND_SPECS: Record<SoundKey, SoundSpec> = {
  deal: { key: 'deal', file: 'deal.mp3', volume: 50, priority: 4, chatGated: false },
  turn: { key: 'turn', file: 'turn.mp3', volume: 45, priority: 2, chatGated: false },
  play: { key: 'play', file: 'play.mp3', volume: 55, priority: 3, chatGated: false },
  sweep: { key: 'sweep', file: 'sweep.mp3', volume: 70, priority: 2, chatGated: false },
  combo: { key: 'combo', file: 'combo.mp3', volume: 75, priority: 2, chatGated: false },
  bomb: { key: 'bomb', file: 'bomb.mp3', volume: 85, priority: 1, chatGated: false },
  big_bomb: { key: 'big_bomb', file: 'big_bomb.mp3', volume: 95, priority: 0, chatGated: false },
  wild: { key: 'wild', file: 'wild.mp3', volume: 75, priority: 2, chatGated: false },
  pass: { key: 'pass', file: 'pass.mp3', volume: 35, priority: 4, chatGated: false },
  trick: { key: 'trick', file: 'trick.mp3', volume: 60, priority: 3, chatGated: false },
  score_gain: { key: 'score_gain', file: 'score_gain.mp3', volume: 65, priority: 2, chatGated: false },
  score_loss: { key: 'score_loss', file: 'score_loss.mp3', volume: 65, priority: 2, chatGated: false },
  settled: { key: 'settled', file: 'settled.mp3', volume: 90, priority: 0, chatGated: false },
  match_over: { key: 'match_over', file: 'match_over.mp3', volume: 95, priority: 0, chatGated: false },
  auto: { key: 'auto', file: 'auto.mp3', volume: 50, priority: 3, chatGated: false },
  chat: { key: 'chat', file: 'chat.mp3', volume: 40, priority: 4, chatGated: true },
  bid: { key: 'bid', file: 'bid.mp3', volume: 60, priority: 3, chatGated: false },
  trump: { key: 'trump', file: 'trump.mp3', volume: 70, priority: 2, chatGated: false },
  counter: { key: 'counter', file: 'counter.mp3', volume: 85, priority: 1, chatGated: false },
  bottom: { key: 'bottom', file: 'bottom.mp3', volume: 80, priority: 1, chatGated: false },
  reveal_bright: { key: 'reveal_bright', file: 'reveal_bright.mp3', volume: 70, priority: 2, chatGated: false },
  reveal_dim: { key: 'reveal_dim', file: 'reveal_dim.mp3', volume: 60, priority: 2, chatGated: false },
  tribute: { key: 'tribute', file: 'tribute.mp3', volume: 65, priority: 3, chatGated: false },
  anti_tribute: { key: 'anti_tribute', file: 'anti_tribute.mp3', volume: 75, priority: 2, chatGated: false },
  ace: { key: 'ace', file: 'ace.mp3', volume: 95, priority: 0, chatGated: false }
}

export const SOUND_KEYS = Object.keys(SOUND_SPECS) as SoundKey[]

/** 预加载清单（顺序无关，Promise.allSettled 并发拉取） */
export const SOUND_URLS: Record<SoundKey, string> = SOUND_KEYS.reduce((acc, key) => {
  acc[key] = sfxUrl(key)
  return acc
}, {} as Record<SoundKey, string>)

/**
 * 资源 URL：跟随构建 base（生产 `/pokerapp/audio/sfx/...`，开发 `/audio/sfx/...`）。
 * 末尾带 `?v=` 即可强制刷新缓存（08 §7）。
 */
export function sfxUrl(key: SoundKey): string {
  const spec = SOUND_SPECS[key]
  const base = (import.meta.env.BASE_URL as string | undefined) || '/'
  return `${base}audio/sfx/${spec.file}`
}

/** 数字越小越重要 */
export function priorityOf(key: SoundKey): SoundPriority {
  return SOUND_SPECS[key].priority
}

/** 一次映射结果：允许同一事件带增益（如抠底 `squeeze_score > 0`） */
export interface SoundCue {
  key: SoundKey
  /** 额外增益系数，缺省 1 */
  gain?: number
}
