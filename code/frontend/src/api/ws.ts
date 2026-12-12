/**
 * 牌桌 WebSocket 客户端（04 §9）。
 *
 * - 地址：`VITE_WS_BASE` 默认 `/pokerws`，生产由 Nginx 转发到后端 `/ws`；
 *   握手带 `token` + `code`（邀请码即入场凭证，04 §9.1）；
 * - 心跳：20 秒 `ping`，50 秒收不到任何下行就主动断开重连；
 * - 重连：指数退避 1/2/4/8 秒，服务端终态关闭码（4001–4005）不重连；
 * - 这里只搬运信封，**不解释业务**；`seq` / `last_seq` 的补偿交给 store。
 */

import { getToken } from './http'

type MessageHandler = (type: string, data: Record<string, unknown>, seq: number | null) => void
type StatusHandler = (connected: boolean, detail?: string) => void
type OpenHandler = (reconnected: boolean) => void
type TerminalHandler = (code: string, message: string) => void

const WS_BASE = (import.meta.env.VITE_WS_BASE || '/pokerws').replace(/\/+$/, '')
const BASE_DELAY = 1000
const MAX_DELAY = 8000
const HEARTBEAT_MS = 20000
const STALE_MS = 50000

/** 服务端明确拒绝、重连也不会成功的关闭码（04 §9.1、§10.2） */
const TERMINAL_CLOSE: Record<number, { code: string; message: string }> = {
  4001: { code: 'UNAUTHORIZED', message: '登录已失效，请重新登录' },
  4002: { code: 'BAD_VERSION', message: '客户端版本与服务器不一致，请刷新页面' },
  4003: { code: 'FORBIDDEN', message: '该牌桌暂时不能进入' },
  4004: { code: 'ROOM_NOT_FOUND', message: '房间不存在或已关闭' },
  4005: { code: 'ROOM_SPECTATE_FULL', message: '围观人数已满，无法进入' }
}

let socket: WebSocket | null = null
let onMessage: MessageHandler | null = null
let onStatus: StatusHandler | null = null
let onOpen: OpenHandler | null = null
let onTerminal: TerminalHandler | null = null

let activeCode = ''
let attempts = 0
let closedByUser = false
let everOpened = false
let lastInboundAt = 0

let heartbeat: number | undefined
let reconnectTimer: number | undefined
let staleTimer: number | undefined

export function setMessageHandler(handler: MessageHandler | null): void {
  onMessage = handler
}

export function setStatusHandler(handler: StatusHandler | null): void {
  onStatus = handler
}

/** 每次握手成功回调；`reconnected=true` 表示不是本次进入房间的第一次连接 */
export function setOpenHandler(handler: OpenHandler | null): void {
  onOpen = handler
}

/** 终态关闭（4001–4005）：不再自动重连，由页面展示原因 */
export function setTerminalHandler(handler: TerminalHandler | null): void {
  onTerminal = handler
}

function buildUrl(code: string): string {
  const query = new URLSearchParams({ token: getToken(), code }).toString()
  if (/^wss?:\/\//i.test(WS_BASE)) return `${WS_BASE}?${query}`
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${location.host}${WS_BASE}?${query}`
}


function startHeartbeat(): void {
  stopHeartbeat()
  lastInboundAt = Date.now()
  heartbeat = window.setInterval(() => {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: 'ping', data: {} }))
    }
  }, HEARTBEAT_MS)
  staleTimer = window.setInterval(() => {
    if (socket && socket.readyState === WebSocket.OPEN && Date.now() - lastInboundAt > STALE_MS) {
      // 半开连接：服务端已经收不到我们的动作，主动断开走退避重连
      socket.close()
    }
  }, 10000)
}

function stopHeartbeat(): void {
  if (heartbeat !== undefined) {
    window.clearInterval(heartbeat)
    heartbeat = undefined
  }
  if (staleTimer !== undefined) {
    window.clearInterval(staleTimer)
    staleTimer = undefined
  }
}

function clearReconnect(): void {
  if (reconnectTimer !== undefined) {
    window.clearTimeout(reconnectTimer)
    reconnectTimer = undefined
  }
}

function scheduleReconnect(): void {
  if (closedByUser || !activeCode) return
  const delay = Math.min(BASE_DELAY * 2 ** attempts, MAX_DELAY)
  attempts += 1
  onStatus?.(false, `连接断开，${Math.round(delay / 1000)} 秒后重连`)
  clearReconnect()
  reconnectTimer = window.setTimeout(() => openSocket(activeCode), delay)
}

/** 打开（或重新打开）某个房间的连接；同一房间重复调用会先关旧连接 */
export function openSocket(code: string): void {
  const switchingRoom = code !== activeCode
  activeCode = code
  closedByUser = false
  if (switchingRoom) {
    attempts = 0
    everOpened = false
  }
  clearReconnect()
  stopHeartbeat()
  if (socket) {
    socket.onopen = null
    socket.onmessage = null
    socket.onclose = null
    socket.onerror = null
    try {
      socket.close()
    } catch {
      // 关闭旧连接失败不影响新建
    }
    socket = null
  }

  socket = new WebSocket(buildUrl(code))

  socket.onopen = () => {
    attempts = 0
    lastInboundAt = Date.now()
    startHeartbeat()
    onStatus?.(true)
    onOpen?.(everOpened)
    everOpened = true
  }

  socket.onmessage = (event) => {
    lastInboundAt = Date.now()
    const payload = safeParse(String(event.data))
    if (!payload || typeof payload.type !== 'string') return
    const seq = typeof payload.seq === 'number' ? payload.seq : null
    onMessage?.(payload.type, (payload.data as Record<string, unknown>) || {}, seq)
  }

  socket.onclose = (event) => {
    stopHeartbeat()
    socket = null
    const terminal = TERMINAL_CLOSE[event.code]
    if (terminal) {
      closedByUser = true
      onStatus?.(false)
      onTerminal?.(terminal.code, terminal.message)
      return
    }
    onStatus?.(false)
    scheduleReconnect()
  }

  socket.onerror = () => {
    // 具体原因由随后的 close 事件给出，这里只更新状态，避免覆盖重连倒计时文案
    onStatus?.(false)
  }
}

function safeParse(raw: string): { type?: unknown; seq?: unknown; data?: unknown } | null {
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

/** 发一条 WS 消息；`false` 表示连接不在 OPEN（调用方必须据此禁用按钮/兜底） */
export function sendMessage(type: string, data: Record<string, unknown> = {}): boolean {
  if (!socket || socket.readyState !== WebSocket.OPEN) return false
  try {
    socket.send(JSON.stringify({ type, data }))
    return true
  } catch {
    return false
  }
}

export function isSocketOpen(): boolean {
  return Boolean(socket && socket.readyState === WebSocket.OPEN)
}

export function closeSocket(): void {
  closedByUser = true
  activeCode = ''
  everOpened = false
  attempts = 0
  clearReconnect()
  stopHeartbeat()
  if (socket) {
    socket.onopen = null
    socket.onmessage = null
    socket.onclose = null
    socket.onerror = null
    try {
      socket.close()
    } catch {
      // 已断开
    }
    socket = null
  }
  onStatus?.(false)
}
