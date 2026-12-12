/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, unknown>
  export default component
}

declare const __APP_VERSION__: string

interface ImportMetaEnv {
  /** 接口前缀，默认 `/pokerapi`（生产由 Nginx 去前缀，04 §1） */
  readonly VITE_API_BASE?: string
  /** WS 前缀，默认 `/pokerws`（生产由 Nginx 转发到后端 `/ws`，04 §1） */
  readonly VITE_WS_BASE?: string
  /** 规则细则在线地址，默认指向仓库 plan/07-规则细则.md */
  readonly VITE_RULE_DOC_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
