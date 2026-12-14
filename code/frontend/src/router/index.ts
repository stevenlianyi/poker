import { createRouter, createWebHistory } from 'vue-router'

import { installGuards } from './guards'

/** 桌面端路由（05 §3）；守卫与手机端同源，见 `guards.ts` */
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

installGuards(router)

export default router
