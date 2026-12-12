import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

import pkg from './package.json'

/**
 * 部署前缀固定 `/pokerapp/`（05 §5.2）：牌面走 `BASE_URL + cards/...`，
 * 与 Nginx 挂载点一致。开发态同样带前缀，避免「本地能跑、线上白屏」。
 *
 * dev 代理（04 §1）：`/pokerapi` → `http://127.0.0.1:8010/api`，
 * `/pokerws` → `ws://127.0.0.1:8010/ws`。target 自带 `/api`，所以 rewrite 只做去前缀。
 */
export default defineConfig({
  plugins: [vue()],
  base: '/pokerapp/',
  // 版本号唯一来源：package.json 的 version，登录页只读它（与后端 VERSION 镜像，S7 任务 10）
  define: {
    __APP_VERSION__: JSON.stringify(pkg.version)
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/pokerapi': {
        target: 'http://127.0.0.1:8010/api',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/pokerapi/, '')
      },
      '/pokerws': {
        target: 'ws://127.0.0.1:8010/ws',
        ws: true,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/pokerws/, '')
      }
    }
  },
  build: {
    outDir: 'dist',
    chunkSizeWarningLimit: 900
  }
})
