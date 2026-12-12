/** 账号与会话（04 §2、§8A） */

import { api } from './http'
import type { AuthOptions, AuthSession, HealthInfo, UserInfo } from '../types'

export function login(loginId: string, passwd: string): Promise<AuthSession> {
  return api.post<AuthSession>('/auth/login', { login_id: loginId, passwd })
}

export function me(): Promise<{ user: UserInfo }> {
  return api.get<{ user: UserInfo }>('/auth/me')
}

export function logout(): Promise<{ ok: boolean }> {
  return api.post<{ ok: boolean }>('/auth/logout')
}

export function options(): Promise<AuthOptions> {
  return api.get<AuthOptions>('/auth/options')
}

export function health(): Promise<HealthInfo> {
  return api.get<HealthInfo>('/health')
}

export function verifyCode(
  loginId: string,
  scene: 'register' | 'reset'
): Promise<{ ok: boolean; cooldown_seconds: number; expire_seconds: number }> {
  return api.post('/auth/verify-code', { login_id: loginId, scene })
}

export function register(payload: {
  login_id: string
  passwd: string
  verify_code: string
  nick_name?: string
}): Promise<{ ok: boolean; login_id: string }> {
  return api.post('/auth/register', payload)
}

export function resetPassword(payload: {
  login_id: string
  verify_code: string
  new_passwd: string
}): Promise<{ ok: boolean }> {
  return api.post('/auth/password/reset', payload)
}
