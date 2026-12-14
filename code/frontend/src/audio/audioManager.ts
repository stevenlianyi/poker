/**
 * plan/08 §4/§5 的播放内核：单例、预加载、手势解锁、限流、降级。
 *
 * 只用浏览器原生 API（AudioContext + HTMLAudioElement），不引入第三方音频库。
 * 任何异常一律静音降级：只 `console.debug`，不抛错，不阻断对局。
 */
import { reactive } from 'vue'

import { SOUND_KEYS, SOUND_SPECS, sfxUrl, type SoundKey, type SoundPriority } from './soundKeys'
import { VOICE_PRELOAD_IDS, voiceUrl } from './voiceMap'

/* 08 §4 共享控制常量 */
const MAX_CONCURRENT = 4
const DEDUPE_MS = 150
const P0_SUPPRESS_MS = 200
const QUEUE_TIMEOUT_MS = 300
const RESUME_MUTE_MS = 800
const FADE_OUT_SECONDS = 0.03
const FALLBACK_POOL_SIZE = 4
const MAX_PENDING = 8

export interface AudioRuntimeState {
  /** 用户总开关（关闭后不建音源、不发请求） */
  enabled: boolean
  /** 用户音量 0–100（主增益 = volume / 100） */
  volume: number
  /** 首次用户手势解锁成功 */
  unlocked: boolean
  /** 播放通道：WebAudio 优先，其次 HTMLAudio 池，都不可用则 none */
  mode: 'webaudio' | 'htmlaudio' | 'none'
  /** 已解码可用数量 / 25 */
  loaded: number
  total: number
}

export const audioState = reactive<AudioRuntimeState>({
  enabled: true,
  volume: 70,
  unlocked: false,
  mode: 'webaudio',
  loaded: 0,
  total: SOUND_KEYS.length
})

/** 一次播放的抽象目标 */
interface PlayTarget {
  id: string
  url: string
  volume: number
  priority: SoundPriority
}

interface WebChannel {
  id: string
  priority: SoundPriority
  startedAt: number
  source: AudioBufferSourceNode
  gain: GainNode
}

interface FallbackChannel {
  id: string
  priority: SoundPriority
  startedAt: number
  element: HTMLAudioElement
}

interface PendingPlay {
  target: PlayTarget
  factor: number
  queuedAt: number
}

let ctx: AudioContext | null = null
let master: GainNode | null = null
/** SFX 用键名，人声用 `voice:<id>`，共用同一套通道内核 */
const buffers = new Map<string, AudioBuffer>()
const loading = new Map<string, Promise<void>>()
const unavailable = new Set<string>()
const lastPlayedAt = new Map<string, number>()
const debugKeys = new Set<string>()
/** voice id → 目标音量（人声统一 85，避免盖过牌桌文字播报） */
const VOICE_VOLUME = 85

/** 08 §4 排队：超过 300ms 未拿到通道直接丢弃 */
const pending: PendingPlay[] = []
/** makeRoom → dropChannel → drainPending 的重入保护 */
let draining = false

const webChannels: WebChannel[] = []
const fallbackChannels: FallbackChannel[] = []
const fallbackPool: HTMLAudioElement[] = []
let fallbackCursor = 0

let suppressUntil = 0
let muteUntil = 0
let gestureBound = false
let visibilityBound = false

function nowMs(): number {
  return typeof performance !== 'undefined' ? performance.now() : Date.now()
}

function masterValue(): number {
  return Math.max(0, Math.min(1, audioState.volume / 100))
}

function soundDataSaver(): boolean {
  const connection = (navigator as { connection?: { saveData?: boolean } } | undefined)?.connection
  return Boolean(connection?.saveData)
}

function debugOnce(key: string, message: string, error?: unknown): void {
  if (debugKeys.has(key)) return
  debugKeys.add(key)
  console.debug(`[audio] ${message}`, error)
}

function ensureContext(): AudioContext | null {
  if (ctx) return ctx
  if (!audioState.enabled) return null
  if (typeof window === 'undefined') {
    audioState.mode = 'htmlaudio'
    return null
  }
  const Ctor = (window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext })
    .AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctor) {
    audioState.mode = 'htmlaudio'
    return null
  }
  try {
    ctx = new Ctor()
    master = ctx.createGain()
    master.gain.value = masterValue()
    master.connect(ctx.destination)
    audioState.mode = 'webaudio'
    bindVisibility()
    return ctx
  } catch (error) {
    console.debug('[audio] AudioContext 不可用，回退 HTMLAudio', error)
    ctx = null
    master = null
    audioState.mode = 'htmlaudio'
    bindVisibility()
    return null
  }
}

/** 首次用户手势中创建/恢复 AudioContext；失败等下次手势重试 */
export function unlockAudio(): void {
  if (!audioState.enabled) return
  const audioCtx = ensureContext()
  if (!audioCtx) {
    if (audioState.mode === 'htmlaudio') markUnlocked()
    return
  }
  if (audioCtx.state === 'running') {
    markUnlocked()
    return
  }
  // iOS 需要在手势内先播一个静音 buffer
  try {
    const silent = audioCtx.createBuffer(1, 1, 22050)
    const source = audioCtx.createBufferSource()
    source.buffer = silent
    source.connect(audioCtx.destination)
    source.start(0)
  } catch (error) {
    console.debug('[audio] 静音探针失败', error)
  }
  audioCtx
    .resume()
    .then(() => {
      if (audioCtx.state === 'running') markUnlocked()
    })
    .catch((error) => {
      console.debug('[audio] resume 失败，等待下一次手势', error)
    })
}

function markUnlocked(): void {
  if (audioState.unlocked) return
  audioState.unlocked = true
  unbindGestures()
  void preloadSounds()
}

const gestureHandler = (): void => unlockAudio()

/** App.vue 挂载时调用：绑定首次手势与可见性监听 */
export function bindAudioGestures(): void {
  if (gestureBound || typeof window === 'undefined') return
  gestureBound = true
  bindVisibility()
  window.addEventListener('pointerdown', gestureHandler, { capture: true, passive: true })
  window.addEventListener('keydown', gestureHandler, { capture: true })
  window.addEventListener('touchstart', gestureHandler, { capture: true, passive: true })
}

function unbindGestures(): void {
  if (!gestureBound || typeof window === 'undefined') return
  gestureBound = false
  window.removeEventListener('pointerdown', gestureHandler, { capture: true })
  window.removeEventListener('keydown', gestureHandler, { capture: true })
  window.removeEventListener('touchstart', gestureHandler, { capture: true })
}

function bindVisibility(): void {
  if (visibilityBound || typeof document === 'undefined') return
  visibilityBound = true
  document.addEventListener('visibilitychange', handleVisibilityChange)
}

/** 隐藏时 stopAll + suspend；回前台 800ms 静音且不补播（08 §4） */
export function handleVisibilityChange(): void {
  if (typeof document === 'undefined') return
  if (document.visibilityState === 'hidden') {
    stopAll(0.01)
    pending.length = 0
    if (ctx && ctx.state === 'running') ctx.suspend().catch(() => {})
    return
  }
  muteUntil = nowMs() + RESUME_MUTE_MS
  suppressUntil = 0
  pending.length = 0
  if (ctx && audioState.unlocked) ctx.resume().catch(() => {})
}

/** 重连成功 / 快照恢复后调用：吞掉恢复期与随后的突兀事件 */
export function notifyConnectionRestored(): void {
  muteUntil = nowMs() + RESUME_MUTE_MS
  suppressUntil = 0
  pending.length = 0
}

/** SFX 与人声共用的加载器；失败只标记该资源 unavailable */
async function loadResource(id: string, url: string, label: string): Promise<void> {
  if (buffers.has(id) || unavailable.has(id)) return
  const running = loading.get(id)
  if (running) return running

  const task = (async () => {
    try {
      const response = await fetch(url, { cache: 'force-cache' })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      if (audioState.mode === 'htmlaudio') return
      const data = await response.arrayBuffer()
      const audioCtx = ensureContext()
      if (!audioCtx) throw new Error('AudioContext unavailable')
      const buffer = await audioCtx.decodeAudioData(data)
      buffers.set(id, buffer)
    } catch (error) {
      // 08 §4.4：单资源失败只静音该资源，debug 一次，其余照常
      unavailable.add(id)
      debugOnce(id, `${label} ${id} 加载/解码失败，已跳过`, error)
    } finally {
      loading.delete(id)
      audioState.loaded = buffers.size
    }
  })()

  loading.set(id, task)
  return task
}

function loadOne(key: SoundKey): Promise<void> {
  return loadResource(key, sfxUrl(key), '音效')
}

function loadVoice(id: string): Promise<void> {
  return loadResource(`voice:${id}`, voiceUrl(id), '人声')
}

/** 进桌预加载：Promise.allSettled，单资源失败不影响其他；saveData 下不预加载 */
export async function preloadSounds(): Promise<void> {
  if (!audioState.enabled) return
  if (soundDataSaver()) return
  if (audioState.mode === 'webaudio' && !ctx) return
  if (!audioState.unlocked && audioState.mode === 'webaudio') return
  await Promise.allSettled([
    ...SOUND_KEYS.map((key) => loadOne(key)),
    ...VOICE_PRELOAD_IDS.map((id) => loadVoice(id))
  ])
}

/** 事件键人声已在 preloadSounds 内加载；此函数供显式补拉（如设置页试听前） */
export async function preloadVoices(): Promise<void> {
  if (!audioState.enabled || soundDataSaver()) return
  await Promise.allSettled(VOICE_PRELOAD_IDS.map((id) => loadVoice(id)))
}

function lowestPriorityChannel(): WebChannel | null {
  let victim: WebChannel | null = null
  for (const channel of webChannels) {
    if (!victim) {
      victim = channel
      continue
    }
    if (channel.priority > victim.priority || (channel.priority === victim.priority && channel.startedAt < victim.startedAt)) {
      victim = channel
    }
  }
  return victim
}

function dropChannel(channel: WebChannel, fade = FADE_OUT_SECONDS): void {
  const index = webChannels.indexOf(channel)
  if (index >= 0) webChannels.splice(index, 1)
  const audioCtx = ctx
  if (!audioCtx) return
  try {
    const at = audioCtx.currentTime
    if (fade > 0) {
      channel.gain.gain.cancelScheduledValues(at)
      channel.gain.gain.setValueAtTime(channel.gain.gain.value, at)
      channel.gain.gain.linearRampToValueAtTime(0, at + fade)
      channel.source.stop(at + fade + 0.01)
    } else {
      channel.source.stop()
    }
  } catch {
    // 已结束的 source 再次 stop 会抛，忽略
  }
  drainPending(nowMs())
}

function makeRoom(priority: SoundPriority, startedAt: number): boolean {
  while (webChannels.length >= MAX_CONCURRENT) {
    const victim = lowestPriorityChannel()
    if (!victim) break
    // 同级别丢更早的；若在播的比新来的更重要，则丢新来的
    if (victim.priority >= priority) dropChannel(victim)
    else return false
  }
  return webChannels.length < MAX_CONCURRENT
}

function dropFallback(channel: FallbackChannel): void {
  const index = fallbackChannels.indexOf(channel)
  if (index >= 0) fallbackChannels.splice(index, 1)
  try {
    channel.element.pause()
    channel.element.currentTime = 0
  } catch {
    // 忽略
  }
}

function fallbackElement(): HTMLAudioElement | null {
  if (typeof Audio === 'undefined') return null
  if (fallbackPool.length < FALLBACK_POOL_SIZE) {
    try {
      const element = new Audio()
      element.preload = 'auto'
      fallbackPool.push(element)
    } catch (error) {
      console.debug('[audio] HTMLAudio 不可用', error)
      return null
    }
  }
  const element = fallbackPool[fallbackCursor % fallbackPool.length]
  fallbackCursor += 1
  return element
}

function playFallback(target: PlayTarget, factor: number): void {
  while (fallbackChannels.length >= MAX_CONCURRENT) {
    let victim: FallbackChannel | null = null
    for (const channel of fallbackChannels) {
      if (!victim || channel.priority > victim.priority) victim = channel
    }
    if (!victim || victim.priority < target.priority) return
    dropFallback(victim)
  }
  const element = fallbackElement()
  if (!element) {
    audioState.mode = 'none'
    return
  }
  const volume = Math.max(0, Math.min(1, (target.volume / 100) * factor * masterValue()))
  element.src = target.url
  element.volume = volume
  try {
    element.currentTime = 0
  } catch {
    // 新元素可能尚未可写，忽略
  }
  const channel: FallbackChannel = { id: target.id, priority: target.priority, startedAt: nowMs(), element }
  fallbackChannels.push(channel)
  const playing = element.play()
  if (playing && typeof playing.catch === 'function') {
    playing.catch((error) => {
      dropFallback(channel)
      console.debug(`[audio] HTMLAudio 播放 ${target.id} 被拦截或失败`, error)
    })
  }
  element.onended = () => dropFallback(channel)
}

function playDecoded(target: PlayTarget, buffer: AudioBuffer, factor: number, startedAt: number): boolean {
  const audioCtx = ctx
  if (!audioCtx) return false
  try {
    const source = audioCtx.createBufferSource()
    source.buffer = buffer
    const gain = audioCtx.createGain()
    gain.gain.value = Math.max(0, Math.min(1, (target.volume / 100) * factor))
    source.connect(gain)
    if (master) gain.connect(master)
    else gain.connect(audioCtx.destination)
    const channel: WebChannel = { id: target.id, priority: target.priority, startedAt, source, gain }
    webChannels.push(channel)
    source.onended = () => dropChannel(channel)
    source.start(0)
    if (target.priority === 0) suppressUntil = startedAt + P0_SUPPRESS_MS
    return true
  } catch (error) {
    console.debug(`[audio] 播放 ${target.id} 失败`, error)
    return false
  }
}

/** 排队项超 300ms 丢弃；拿到通道才真正播放并记去重时间戳 */
function drainPending(now: number): void {
  if (draining || !pending.length) return
  draining = true
  try {
    for (let index = pending.length - 1; index >= 0; index -= 1) {
      const item = pending[index]
      if (now - item.queuedAt > QUEUE_TIMEOUT_MS || now < muteUntil) {
        pending.splice(index, 1)
        continue
      }
      if (!makeRoom(item.target.priority, now)) continue
      pending.splice(index, 1)
      const buffer = buffers.get(item.target.id)
      if (buffer && playDecoded(item.target, buffer, item.factor, now)) {
        lastPlayedAt.set(item.target.id, now)
      }
    }
  } finally {
    draining = false
  }
}

export interface PlayOptions {
  /** 额外增益系数（如抠底 `squeeze_score > 0` 提高增益） */
  gain?: number
  /** 聊天音效：需 chatSoundFlag=1 */
  chatAllowed?: boolean
}

export interface VoicePlayOptions extends PlayOptions {
  /** 人声优先级，默认 P3；P0 事件传 0 以参与 200ms 抑制 */
  priority?: SoundPriority
}

/** SFX 与人声共用的播放内核：限流、降级、排队都在这里 */
function startPlay(id: string, url: string, volume: number, priority: SoundPriority, options: PlayOptions): void {
  if (!audioState.enabled || audioState.mode === 'none') return
  if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return

  const now = nowMs()
  drainPending(now)
  if (now < muteUntil) return
  // P0 后 200ms 内到达的 P3/P4 直接丢弃，不排队
  if (priority >= 3 && now < suppressUntil) return
  const last = lastPlayedAt.get(id)
  if (last !== undefined && now - last < DEDUPE_MS) return
  if (unavailable.has(id)) return

  const factor = Math.max(0, options.gain ?? 1)
  const target: PlayTarget = { id, url, volume, priority }

  if (audioState.mode === 'htmlaudio') {
    lastPlayedAt.set(id, now)
    playFallback(target, factor)
    return
  }

  const audioCtx = ctx
  if (!audioCtx || audioCtx.state !== 'running') return

  const buffer = buffers.get(id)
  if (!buffer) {
    // saveData 或尚未加载：按需拉取一次，本次静音
    void loadResource(id, url, id.startsWith('voice:') ? '人声' : '音效')
    return
  }

  if (!makeRoom(priority, now)) {
    // 08 §4 排队超时 300ms；已满时不硬播，进短队列等候
    if (pending.length < MAX_PENDING) pending.push({ target, factor, queuedAt: now })
    return
  }
  if (playDecoded(target, buffer, factor, now)) lastPlayedAt.set(id, now)
}

/** 播放一个合成音效键；无匹配人声时由调用方回退到这里 */
export function playSound(key: SoundKey, options: PlayOptions = {}): void {
  const spec = SOUND_SPECS[key]
  if (spec.chatGated && options.chatAllowed === false) return
  startPlay(key, sfxUrl(key), spec.volume, spec.priority, options)
}

/** 播放 voice-xiaoyi 人声；与 SFX 共用并发/去重/静音/降级内核 */
export function playVoice(id: string, options: VoicePlayOptions = {}): void {
  startPlay(`voice:${id}`, voiceUrl(id), VOICE_VOLUME, options.priority ?? 3, options)
}

/** 试听合成音：不受 150ms 去重与静音期影响，但仍尊重总开关/解锁状态 */
export function previewSound(key: SoundKey): void {
  if (!audioState.enabled) return
  lastPlayedAt.delete(key)
  muteUntil = 0
  suppressUntil = 0
  playSound(key, { gain: 1 })
}

/** 试听人声：同上，优先级按事件键给出 */
export function previewVoice(id: string, priority: SoundPriority = 3): void {
  if (!audioState.enabled) return
  const target = `voice:${id}`
  lastPlayedAt.delete(target)
  muteUntil = 0
  suppressUntil = 0
  playVoice(id, { gain: 1, priority })
}

/** 停止所有通道（30ms 淡出，避免爆音） */
export function stopAll(fadeSeconds = FADE_OUT_SECONDS): void {
  pending.length = 0
  for (const channel of [...webChannels]) dropChannel(channel, fadeSeconds)
  for (const channel of [...fallbackChannels]) dropFallback(channel)
}

export function setAudioEnabled(enabled: boolean): void {
  audioState.enabled = enabled
  if (!enabled) {
    stopAll(0.01)
    if (master) master.gain.value = 0
    return
  }
  if (master) master.gain.value = masterValue()
  if (audioState.unlocked) void preloadSounds()
}

export function setAudioVolume(volume: number): void {
  const next = Math.max(0, Math.min(100, Math.round(Number.isFinite(volume) ? volume : 70)))
  audioState.volume = next
  if (master) master.gain.value = masterValue()
}

/** 测试/排障辅助：清空限流状态 */
export function resetAudioLimits(): void {
  lastPlayedAt.clear()
  pending.length = 0
  suppressUntil = 0
  muteUntil = 0
}

/** 测试/排障辅助：查看当前通道、已解码与已降级的键 */
export function audioDebug(): {
  channels: string[]
  fallback: string[]
  buffers: string[]
  unavailable: string[]
  pending: number
  mutedMs: number
  suppressedMs: number
} {
  const now = nowMs()
  return {
    channels: webChannels.map((channel) => channel.id),
    fallback: fallbackChannels.map((channel) => channel.id),
    buffers: [...buffers.keys()],
    unavailable: [...unavailable],
    pending: pending.length,
    mutedMs: Math.max(0, Math.round(muteUntil - now)),
    suppressedMs: Math.max(0, Math.round(suppressUntil - now))
  }
}

export const audioManager = {
  state: audioState,
  unlock: unlockAudio,
  bindGestures: bindAudioGestures,
  preload: preloadSounds,
  preloadVoices,
  play: playSound,
  playVoice,
  preview: previewSound,
  previewVoice,
  stopAll,
  setEnabled: setAudioEnabled,
  setVolume: setAudioVolume,
  notifyConnectionRestored,
  handleVisibilityChange,
  resetLimits: resetAudioLimits,
  debug: audioDebug,
  unavailableKeys: (): string[] => [...unavailable]
}
