import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'

import pkg from './package.json'

/**
 * Vite 的 SPA 回退默认指向 index.html（桌面入口），手机模式直接打开深链会串到桌面端。
 * 与线上 Nginx 的 `try_files … /pokermobile/mobile.html` 对齐，只改写 HTML 导航请求。
 */
function mobileSpaFallback(): Plugin {
  return {
    name: 'mobile-spa-fallback',
    configureServer(server) {
      // 本工程 tsconfig 只引入 vite/client（不含 @types/node），这里只需三个 HTTP 字段
      server.middlewares.use((rawReq, _res, next) => {
        const req = rawReq as {
          method?: string
          headers: { accept?: string | string[] }
          url: string
        }
        if (req.method !== 'GET' && req.method !== 'HEAD') return next()
        if (!String(req.headers.accept || '').includes('text/html')) return next()
        const url = req.url || '/'
        const path = url.split('?')[0]
        const prefix = '/pokermobile/'
        if (!path.startsWith(prefix)) return next()
        const tail = path.slice(prefix.length)
        // 带扩展名的资源（mobile.html / assets / cards / audio）与 Vite 内部路径交给默认中间件
        if (tail.startsWith('@') || /\.[^/]+$/.test(tail)) return next()
        req.url = `${prefix}mobile.html${url.slice(path.length)}`
        next()
      })
    }
  }
}

/**
 * 同一套源码，两套入口与两份产物（05 §4.9）：
 * - 默认（`npm run dev` / `npm run build`）→ `index.html` + `base=/pokerapp/` → `dist`
 * - `--mode pokermobile`（`dev:mobile` / `build:mobile`）→ `mobile.html` + `base=/pokermobile/` → `dist-mobile`
 *
 * `rollupOptions.input` 显式指定单入口，避免两个 HTML 落在同一份产物里互相污染；
 * 产物按源文件名落地：桌面 `dist/index.html`，手机 `dist-mobile/mobile.html`
 * （所以 Nginx 的 `/pokermobile/` 要写 `index mobile.html;` 且 SPA 回退也指向它）。
 *
 * dev 也保留与线上一致的基路径，避免「本地能跑、线上白屏」；手机端本地开发用
 * `npm run dev:mobile` 打开 http://<host>:5173/pokermobile/。
 *
 * dev 代理（04 §1）：`/pokerapi` → `http://127.0.0.1:8010/api`，
 * `/pokerws` → `ws://127.0.0.1:8010/ws`。target 自带 `/api`，所以 rewrite 只做去前缀。
 */
export default defineConfig(({ mode }) => {
  const mobile = mode === 'pokermobile'

  return {
    plugins: mobile ? [vue(), mobileSpaFallback()] : [vue()],
    base: mobile ? '/pokermobile/' : '/pokerapp/',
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
      outDir: mobile ? 'dist-mobile' : 'dist',
      chunkSizeWarningLimit: 900,
      rollupOptions: {
        input: mobile ? 'mobile.html' : 'index.html'
      }
    }
  }
})
