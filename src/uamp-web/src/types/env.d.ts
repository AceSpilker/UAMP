/// <reference types="vite/client" />

/** 构建时注入的环境变量（.env.development / .env.production） */
interface ImportMetaEnv {
  /** 接口地址前缀，默认 /api/v1 */
  readonly VITE_API_BASE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
