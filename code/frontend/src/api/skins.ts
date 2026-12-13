/**
 * 皮肤接口（04 §8 #38–#39）。
 *
 * 一期只有内置 `cc0-classic`，两个端点都是只读：清单（管理页）与单皮肤 manifest。
 * 两者都带 ETag：模块内缓存上一次内容与指纹，二次请求带 `If-None-Match` 拿 304。
 * 前端不代理图片，也不拼接用户输入路径——URL 全部来自服务端 `assets`。
 */

import { getWithEtag } from './http'
import type { SkinInfo, SkinList, SkinManifest } from '../types'

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === '') continue
    search.set(key, value)
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

interface CacheEntry<T> {
  key: string
  etag: string
  data: T
}

let listCache: CacheEntry<SkinList> | null = null
const manifestCache = new Map<string, CacheEntry<SkinManifest>>()

function normalizeAssets(input: unknown): Record<string, string> {
  const assets: Record<string, string> = {}
  if (!input || typeof input !== 'object') return assets
  for (const [key, value] of Object.entries(input as Record<string, unknown>)) {
    if (typeof value === 'string' && value) assets[key] = value
  }
  return assets
}

function normalizeSkin(input: Partial<SkinInfo> | null | undefined): SkinInfo | null {
  if (!input || !input.skin_code) return null
  const assets = normalizeAssets(input.assets)
  return {
    skin_code: input.skin_code,
    skin_name: input.skin_name || input.skin_code,
    group_id: Number(input.group_id ?? 0),
    builtin: Boolean(input.builtin),
    card_aspect: Number(input.card_aspect ?? 0.7143),
    is_default: Boolean(input.is_default),
    asset_count: Number(input.asset_count ?? Object.keys(assets).length),
    preview_url: input.preview_url || assets.BACK_BLUE || '',
    assets
  }
}

function normalizeList(input: Partial<SkinList> | null): SkinList {
  const skins = Array.isArray(input?.skins)
    ? input!.skins.map((item) => normalizeSkin(item)).filter((item): item is SkinInfo => !!item)
    : []
  return { skins, fallback: input?.fallback || 'cc0-classic' }
}

/** 04 §8 #38：管理页清单；`groupCode` 为空时由服务端取 lastGroupID（系统管理员可只看内置） */
export async function listSkins(groupCode = ''): Promise<SkinList> {
  const key = groupCode || ''
  const cached = listCache && listCache.key === key ? listCache : null
  const result = await getWithEtag<SkinList>(`/skins${query({ group_code: key })}`, cached?.etag)

  if (result.notModified && cached) return cached.data

  const data = normalizeList(result.data)
  listCache = { key, etag: result.etag, data }
  return data
}

/** 04 §8 #39：单皮肤 manifest（`assets` 恒 56 条；未知皮肤抛 404 `SKIN_NOT_FOUND`） */
export async function skinManifest(skinCode: string): Promise<SkinManifest> {
  const code = (skinCode || '').trim()
  const cached = manifestCache.get(code)
  const result = await getWithEtag<SkinManifest>(
    `/skins/${encodeURIComponent(code)}/manifest`,
    cached?.etag
  )

  if (result.notModified && cached) return cached.data

  const data: SkinManifest = {
    skin_code: result.data?.skin_code || code,
    card_aspect: Number(result.data?.card_aspect ?? 0.7143),
    fallback: result.data?.fallback || 'cc0-classic',
    assets: normalizeAssets(result.data?.assets)
  }
  manifestCache.set(code, { key: code, etag: result.etag, data })
  return data
}

/** 切换群后清单指纹失效（避免把上一个群的 ETag 用在另一个群） */
export function resetSkinCache(): void {
  listCache = null
  manifestCache.clear()
}
