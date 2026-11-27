// 请求层自己的配置项：axios 的 AxiosRequestConfig 里没有，这里补上。
import 'axios'

declare module 'axios' {
  export interface AxiosRequestConfig {
    /** 为 true 时收到 401 不触发统一的"会话过期"跳转，由调用方自己处理（路由守卫用） */
    skipUnauthorized?: boolean
  }
}

export {}
