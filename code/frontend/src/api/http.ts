/**
 * REST 基座（04 §1、§10.1）。
 *
 * - 基地址：`VITE_API_BASE`，默认 `/pokerapi`（生产由 Nginx 去前缀）；
 * - 认证：`Authorization: Bearer <JWT>`；
 * - 错误：优先取响应体的 `message` → `detail` → `code`；
 * - 401：只有 `UNAUTHORIZED` 才清 token 并跳 `/login`。登录失败也是 401
 *   （`ACCOUNT_AUTH_FAILED`，04 §10.1），不能被当成会话过期，否则登录页会被踢回自己。
 */

const BASE = (import.meta.env.VITE_API_BASE || '/pokerapi').replace(/\/+$/, '')
const TOKEN_KEY = 'pk_token'
const USER_KEY = 'pk_user'

export class ApiError extends Error {
  status: number
  /** 04 §10.1 的业务错误码，如 ACCOUNT_AUTH_FAILED / RULE_PARAM_VALUE_INVALID */
  code: string

  constructor(status: number, message: string, code = '') {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token: string): void {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export function getStoredUser<T>(): T | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as T
  } catch {
    return null
  }
}

export function setStoredUser(user: unknown): void {
  if (user) localStorage.setItem(USER_KEY, JSON.stringify(user))
  else localStorage.removeItem(USER_KEY)
}

let unauthorizedHandler: (() => void) | null = null

/** App.vue 注册：清 store 并走路由跳 `/login`（避免整页刷新丢状态） */
export function onUnauthorized(handler: () => void): void {
  unauthorizedHandler = handler
}

function clearSession(): void {
  setToken('')
  setStoredUser(null)
}

function handleUnauthorized(): void {
  clearSession()
  if (unauthorizedHandler) {
    unauthorizedHandler()
    return
  }
  // 兜底：路由还没装好时按部署前缀硬跳（/pokerapp/login）
  window.location.replace(`${import.meta.env.BASE_URL}login`)
}

function safeParse(text: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(text)
    return parsed && typeof parsed === 'object' ? (parsed as Record<string, unknown>) : null
  } catch {
    return null
  }
}

function userMessage(payload: Record<string, unknown> | null, fallback: string): string {
  if (!payload) return fallback
  for (const key of ['message', 'detail', 'code'] as const) {
    const value = payload[key]
    if (typeof value === 'string' && value.trim()) return value
  }
  return fallback
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body)
  })

  const text = await response.text()
  const payload = text ? safeParse(text) : null
  const code = typeof payload?.code === 'string' ? payload.code : ''

  if (response.status === 401 && code === 'UNAUTHORIZED') {
    handleUnauthorized()
    throw new ApiError(401, '登录已失效，请重新登录', 'UNAUTHORIZED')
  }

  if (!response.ok) {
    throw new ApiError(response.status, userMessage(payload, '请求失败，请稍后再试'), code)
  }

  return payload as T
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  del: <T>(path: string) => request<T>('DELETE', path)
}

export interface ETagResult<T> {
  /** 304 时为 null（响应体为空），调用方用本地缓存 */
  data: T | null
  etag: string
  notModified: boolean
}

/**
 * 带 `If-None-Match` 的 GET（04 §8 皮肤清单 / manifest）。
 *
 * 304 不是错误：返回 `notModified=true` 且不抛异常。401/错误口径与 `request()` 一致，
 * 避免皮肤页在会话过期时表现与其他页面不同。
 */
export async function getWithEtag<T>(path: string, etag = ''): Promise<ETagResult<T>> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (etag) headers['If-None-Match'] = etag

  const response = await fetch(`${BASE}${path}`, { headers })
  const nextEtag = response.headers.get('ETag') || ''

  if (response.status === 304) {
    return { data: null, etag: nextEtag || etag, notModified: true }
  }

  const text = await response.text()
  const payload = text ? safeParse(text) : null
  const code = typeof payload?.code === 'string' ? payload.code : ''

  if (response.status === 401 && code === 'UNAUTHORIZED') {
    handleUnauthorized()
    throw new ApiError(401, '登录已失效，请重新登录', 'UNAUTHORIZED')
  }

  if (!response.ok) {
    throw new ApiError(response.status, userMessage(payload, '请求失败，请稍后再试'), code)
  }

  return { data: payload as T, etag: nextEtag, notModified: false }
}
