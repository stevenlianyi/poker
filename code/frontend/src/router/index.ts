import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '../stores/auth'
import { useGroupStore } from '../stores/group'

declare module 'vue-router' {
  interface RouteMeta {
    /** 公开页：不做登录校验（/login、/404） */
    public?: boolean
    /** 需要「已选好友群」，无群跳 /groups（05 §3） */
    requiresGroup?: boolean
    /** 群主/管理员或系统管理员（/admin/skins） */
    requiresAdmin?: boolean
    /** 不渲染 AppHeader（登录页整屏） */
    bare?: boolean
  }
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('../views/LoginView.vue'),
      meta: { public: true, bare: true }
    },
    {
      path: '/groups',
      name: 'groups',
      component: () => import('../views/GroupsView.vue')
    },
    {
      path: '/',
      name: 'lobby',
      component: () => import('../views/LobbyView.vue'),
      meta: { requiresGroup: true }
    },
    {
      path: '/rules',
      name: 'rules',
      component: () => import('../views/RulesView.vue'),
      meta: { requiresGroup: true }
    },
    {
      path: '/room/:code',
      name: 'room',
      component: () => import('../views/RoomView.vue'),
      props: true,
      // 牌桌自带单行顶栏（05 §4.5.1），不再叠 AppHeader
      meta: { bare: true }
    },
    {
      path: '/history',
      name: 'history',
      component: () => import('../views/HistoryView.vue')
    },
    {
      path: '/admin/skins',
      name: 'skins',
      component: () => import('../views/SkinsView.vue'),
      meta: { requiresAdmin: true }
    },
    {
      path: '/404',
      name: 'not-found',
      component: () => import('../views/NotFoundView.vue'),
      meta: { public: true }
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/404'
    }
  ],
  scrollBehavior: () => ({ top: 0 })
})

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

export default router
