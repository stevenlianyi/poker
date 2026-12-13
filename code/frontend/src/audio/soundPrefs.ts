/**
 * 音效偏好（plan/08 §5）：总开关、音量、聊天提示。
 *
 * - localStorage 先读，首屏即时生效；`GET /api/prefs` 返回后覆盖本地。
 * - 写操作 500ms 防抖 `updatePrefs()`；失败回滚 UI 并提示。
 * - 只有 SFX 字段，没有 BGM；任何异常都不影响对局。
 */
import { reactive, ref } from 'vue'

import { getPrefs, updatePrefs } from '../api/groups'
import { audioManager } from './audioManager'

const ENABLED_KEY = 'poker.sound.enabled'
const VOLUME_KEY = 'poker.sound.volume'
const CHAT_KEY = 'poker.sound.chat'
const SAVE_DEBOUNCE_MS = 500
const DEFAULT_ENABLED = true
const DEFAULT_VOLUME = 70
const DEFAULT_CHAT = true

export interface SoundPrefsState {
  enabled: boolean
  volume: number
  chat: boolean
}

interface ServerPrefs {
  sound_enabled?: boolean | null
  sound_volume?: number | null
  chat_sound?: boolean | null
}

export const soundPrefs = reactive<SoundPrefsState>({
  enabled: DEFAULT_ENABLED,
  volume: DEFAULT_VOLUME,
  chat: DEFAULT_CHAT
})

/** 保存失败提示（ScoreBoard 常驻一行小字，不打断对局） */
export const soundPrefsError = ref('')

let serverSnapshot: SoundPrefsState = { enabled: DEFAULT_ENABLED, volume: DEFAULT_VOLUME, chat: DEFAULT_CHAT }
let saveTimer: ReturnType<typeof setTimeout> | undefined
let pending: Partial<SoundPrefsState> = {}
let initialised = false

function clampVolume(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_VOLUME
  return Math.max(0, Math.min(100, Math.round(value)))
}

function readLocal(): void {
  try {
    const enabled = localStorage.getItem(ENABLED_KEY)
    const volume = localStorage.getItem(VOLUME_KEY)
    const chat = localStorage.getItem(CHAT_KEY)
    if (enabled !== null) soundPrefs.enabled = enabled === '1'
    if (volume !== null) soundPrefs.volume = clampVolume(Number(volume))
    if (chat !== null) soundPrefs.chat = chat === '1'
  } catch {
    // 隐私模式等场景放弃本地缓存，不影响对局
  }
}

function writeLocal(): void {
  try {
    localStorage.setItem(ENABLED_KEY, soundPrefs.enabled ? '1' : '0')
    localStorage.setItem(VOLUME_KEY, String(soundPrefs.volume))
    localStorage.setItem(CHAT_KEY, soundPrefs.chat ? '1' : '0')
  } catch {
    // 忽略
  }
}

function applyToAudio(): void {
  audioManager.setEnabled(soundPrefs.enabled)
  audioManager.setVolume(soundPrefs.volume)
}

/** 服务端偏好覆盖本地；缺字段一律保留本地值（04 §4 只增字段不删字段） */
export function applyServerPrefs(data: ServerPrefs | null | undefined): void {
  if (!data) return
  if (typeof data.sound_enabled === 'boolean') soundPrefs.enabled = data.sound_enabled
  if (typeof data.sound_volume === 'number') soundPrefs.volume = clampVolume(data.sound_volume)
  if (typeof data.chat_sound === 'boolean') soundPrefs.chat = data.chat_sound
  applyToAudio()
  writeLocal()
  serverSnapshot = { ...soundPrefs }
}

/** 首屏同步：localStorage → 音频内核（即时生效） */
export function initSoundPrefs(): void {
  if (initialised) return
  initialised = true
  readLocal()
  applyToAudio()
}

/** 登录后主动拉取服务端偏好；失败继续用本地缓存，不打断对局 */
export async function refreshSoundPrefs(): Promise<void> {
  if (saveTimer !== undefined || Object.keys(pending).length) return
  try {
    const result = await getPrefs()
    applyServerPrefs(result.prefs)
  } catch {
    // 离线或接口不可用：保留本地缓存
  }
}

async function flush(): Promise<void> {
  saveTimer = undefined
  const patch = pending
  pending = {}
  const payload: Record<string, unknown> = {}
  if (patch.enabled !== undefined) payload.sound_enabled = patch.enabled
  if (patch.volume !== undefined) payload.sound_volume = patch.volume
  if (patch.chat !== undefined) payload.chat_sound = patch.chat
  if (!Object.keys(payload).length) return

  const rollback = { ...serverSnapshot }
  try {
    const result = await updatePrefs(payload)
    applyServerPrefs(result.prefs)
    soundPrefsError.value = ''
  } catch {
    soundPrefs.enabled = rollback.enabled
    soundPrefs.volume = rollback.volume
    soundPrefs.chat = rollback.chat
    writeLocal()
    applyToAudio()
    soundPrefsError.value = '音效设置未保存，已恢复原设置'
  }
}

function queueSave(patch: Partial<SoundPrefsState>): void {
  pending = { ...pending, ...patch }
  if (saveTimer !== undefined) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    void flush()
  }, SAVE_DEBOUNCE_MS)
}

export function setSoundEnabled(enabled: boolean): void {
  if (soundPrefs.enabled === enabled) return
  soundPrefs.enabled = enabled
  writeLocal()
  applyToAudio()
  queueSave({ enabled })
}

export function setSoundVolume(volume: number): void {
  const next = clampVolume(volume)
  if (soundPrefs.volume === next) return
  soundPrefs.volume = next
  writeLocal()
  audioManager.setVolume(next)
  queueSave({ volume: next })
}

export function setChatSound(enabled: boolean): void {
  if (soundPrefs.chat === enabled) return
  soundPrefs.chat = enabled
  writeLocal()
  queueSave({ chat: enabled })
}
