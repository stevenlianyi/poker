import { createRouter, createWebHistory } from 'vue-router'

import { installGuards } from '../router/guards'

/**
 * 手机版路由（05 §4.9）：只保留「打牌闭环」。
 *
 * `/login`、`/groups`、`/`（大厅）、`/room/:code`、`/history`。
 * 规则模板、皮肤、成员管理不实现，统一由 `DesktopOnlySheet` 给「这项请在电脑上操作」。
 * 守卫与桌面同源（`src/router/guards.ts`），只是路由表更小。
 */
const router = createRouter({
  // base 由构建模式决定：/pokermobile/（生产）或（dev 亦同前缀）
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('./views/MobileLoginView.vue'),
      meta: { public: true, bare: true }
    },
    {
      path: '/groups',
      name: 'groups',
      component: () => import('./views/MobileGroupsView.vue')
    },
    {
      path: '/',
      name: 'lobby',
      component: () => import('./views/MobileLobbyView.vue'),
      meta: { requiresGroup: true }
    },
    {
      path: '/room/:code',
      name: 'room',
      component: () => import('./views/MobileRoomView.vue'),
      props: true,
      // 牌桌横屏沉浸，不挂底部 TabBar
      meta: { bare: true }
    },
    {
      path: '/history',
      name: 'history',
      component: () => import('./views/MobileHistoryView.vue')
    },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ],
  scrollBehavior: () => ({ top: 0 })
})

installGuards(router)

export default router
