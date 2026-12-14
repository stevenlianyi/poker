import type { Router } from 'vue-router'

import { useAuthStore } from '../stores/auth'
import { useGroupStore } from '../stores/group'

declare module 'vue-router' {
  interface RouteMeta {
    /** 公开页：不做登录校验（/login、/404） */
    public?: boolean
    /** 需要「已选好友群」，无群跳 /groups（05 §3） */
    requiresGroup?: boolean
    /** 群主/管理员或系统管理员（/admin/skins，仅桌面） */
    requiresAdmin?: boolean
    /** 不渲染桌面 AppHeader / 移动端底部 TabBar */
    bare?: boolean
  }
}

/**
 * 两端同源的路由守卫（05 §3）。
 *
 * 桌面 `router/index.ts` 与手机 `mobile/router.ts` 都装这一份，
 * 差别只在路由表：移动端没有 `/rules`、`/admin/skins`，因此用不到 `requiresAdmin`，
 * 但「已登录访问 /login 回大厅」「未登录带 redirect 去登录」「无群去 /groups」三条口径必须一致。
 */
export function installGuards(router: Router): void {
  router.beforeEach(async (to) => {
    const auth = useAuthStore()
    const group = useGroupStore()

    // 已登录访问 /login → 大厅（05 §3）
    if (to.meta.public) {
      if (to.name === 'login' && auth.isLoggedIn) return { name: 'lobby' }
      return true
    }

    if (!auth.isLoggedIn) {
      return { name: 'login', query: to.fullPath === '/' ? {} : { redirect: to.fullPath } }
    }

    // 刷新页面：token 在 localStorage，档案与群要补拉
    await auth.loadMe()
    if (!auth.isLoggedIn) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }

    if (to.meta.requiresGroup || to.meta.requiresAdmin) {
      try {
        await group.loadGroups()
      } catch {
        // 群列表失败不在这里弹错：页面自身会展示错误条
      }
    }

    // 无群 → /groups（05 §3 守卫）
    if (to.meta.requiresGroup && !group.hasGroups) {
      return { name: 'groups' }
    }

    // 非管理员访问 /admin/skins → 拦回大厅（05 §3）
    if (to.meta.requiresAdmin && !auth.isAdmin && !group.canManage) {
      return { name: 'lobby' }
    }

    return true
  })
}
