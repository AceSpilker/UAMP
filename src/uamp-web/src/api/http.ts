// axios 工厂：门户与后台各一个实例，出自同一个工厂。
// 身份都靠 Cookie，因此都设置 withCredentials；后台的非 GET 请求自动带上 CSRF 令牌；
// 响应统一按 {code, message, data} 解包，错误集中处理，页面代码只关心业务数据。
// 这里是公共代码，不引用任何组件库：出错时的提示走 ui/feedback.ts 的 toast()。
import axios from 'axios'
import type {AxiosError, AxiosRequestConfig, AxiosResponse} from 'axios'
import {i18n, currentLocale} from '@/i18n'
import {toast} from '@/ui/feedback'
import type {ApiErrorData} from '@/types'
import {filenameFromDisposition} from '@/utils/download'
import {syncServerClock} from '@/utils/time'

/** 业务错误码之外，请求层自己会用的两个码：0 = 后端没给错误码（按 HTTP 状态判断）；10005 = 服务端错误 */
export const NO_CODE = 0
export const SERVER_ERROR_CODE = 10005

/** 后端统一错误：code 为业务错误码，0 表示成功。 */
export class BizError extends Error {
  /** HTTP 状态码；超时、断网这类没有响应的错误没有 */
  readonly status?: number

  constructor(
    public code: number,
    message: string,
    public data?: ApiErrorData,
    status?: number,
  ) {
    super(message)
    this.name = 'BizError'
    this.status = status
  }
}

export function isBizError(err: unknown): err is BizError {
  return err instanceof BizError
}

/** 门户会话码：会话未登录或已失效 */
export const PORTAL_SESSION_CODE = 20011
/** 后台会话码：管理员未登录或会话过期 */
export const ADMIN_SESSION_CODE = 40004

/** 是不是"未登录或会话已失效"（HTTP 401，或两个会话码） */
export function isUnauthorizedError(err: unknown): boolean {
  return (
    isBizError(err) &&
    (err.status === 401 || err.code === PORTAL_SESSION_CODE || err.code === ADMIN_SESSION_CODE)
  )
}

/** 响应体的原始形状（解包前）；trace_id 在 data 里（见服务异常提示） */
interface RawBody {
  code?: number
  message?: string
  data?: {trace_id?: unknown}
}

export interface HttpOptions {
  csrf?: boolean
  /** 收到 401（或业务码 40004）时的处理，由会话逻辑决定：后台回登录页，门户回验证页 */
  onUnauthorized?: () => void
}

/** 文件流下载的结果：文件内容与从 Content-Disposition 里取出的文件名 */
export interface DownloadResult {
  blob: Blob
  /** 后端给的文件名；没有给时为 null，由调用方决定默认名 */
  filename: string | null
}

/** 解包后的请求方法：成功时直接得到业务数据（data），失败时抛出 BizError */
export interface Http {
  get<T>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  put<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  patch<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  delete<T>(url: string, config?: AxiosRequestConfig): Promise<T>
  /** 下载文件流（导出接口）。出错时同样抛出 BizError */
  download(url: string, config?: AxiosRequestConfig): Promise<DownloadResult>
}

const API_BASE = import.meta.env.VITE_API_BASE || '/api/v1'

/** 空的筛选项不发给后端：''、null、undefined 都去掉，0 与 false 保留 */
function cleanParams(params: unknown): unknown {
  if (params === null || typeof params !== 'object' || Array.isArray(params)) return params
  const out: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    out[key] = value
  }
  return out
}

/** 下载请求出错时，响应体是一个 Blob，要先读成 JSON 才拿得到错误码 */
async function readBlobBody(blob: Blob): Promise<RawBody | undefined> {
  try {
    return JSON.parse(await blob.text()) as RawBody
  } catch {
    return undefined // 不是 JSON（例如网关返回的纯文本错误页），当作没有响应体
  }
}

function toErrorData(data: unknown): ApiErrorData | undefined {
  return data !== null && typeof data === 'object' ? (data as ApiErrorData) : undefined
}

export function createHttp(opt: HttpOptions = {}): Http {
  const t = i18n.global.t
  const http = axios.create({baseURL: API_BASE, withCredentials: true, timeout: 20000})

  function csrfToken(): string {
    return document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/)?.[1] ?? ''
  }

  http.interceptors.request.use((config) => {
    config.headers['Accept-Language'] = currentLocale() // 让后端知道界面语言
    if (opt.csrf && !['get', 'head', 'options'].includes(config.method ?? 'get')) {
      config.headers['X-CSRFToken'] = decodeURIComponent(csrfToken()) // Django 要求非安全方法带 CSRF 头
    }
    config.params = cleanParams(config.params)
    return config
  })

  http.interceptors.response.use(
    (response) => {
      syncServerClock(response.headers.date) // 用服务端时间校准本机时钟：剩余时间、相对时间都依赖"现在"
      // 文件流（导出）不解包：连同响应头一起交给 download() 去取文件名
      if (response.config.responseType === 'blob' || response.data instanceof Blob) {
        return response as never
      }
      const body = (response.data ?? {}) as RawBody
      if (body.code === 0) return body.data as never // 直接返回业务数据
      // 会话码一般伴随 HTTP 401，在下面的错误处理里；这里兜住 HTTP 200 却带回会话码的写法
      if (
        (body.code === ADMIN_SESSION_CODE || body.code === PORTAL_SESSION_CODE) &&
        !response.config.skipUnauthorized
      ) {
        opt.onUnauthorized?.()
      }
      return Promise.reject(
        new BizError(
          body.code ?? NO_CODE,
          body.message ?? t('common.requestFailed'),
          toErrorData(body.data),
          response.status,
        ),
      )
    },
    async (error: AxiosError<unknown>) => {
      const status = error.response?.status
      if (error.response) syncServerClock(error.response.headers.date)
      let body = error.response?.data as RawBody | Blob | undefined
      if (body instanceof Blob) body = await readBlobBody(body)
      if (
        (status === 401 ||
          body?.code === ADMIN_SESSION_CODE ||
          body?.code === PORTAL_SESSION_CODE) &&
        !error.config?.skipUnauthorized
      ) {
        // 会话过期。守卫自己发起的请求标了 skipUnauthorized，由守卫决定去哪里，这里不跳
        opt.onUnauthorized?.()
      } else if (body?.code === 40007) {
        void toast(t('common.csrfExpired'), 'error') // CSRF 失效
      } else if ((status ?? 0) >= 500) {
        // 后端把 trace_id 放在 data 里：{code, message, data: {trace_id}}
        const traceId = body?.data?.trace_id
        void toast(
          typeof traceId === 'string' && traceId
            ? t('common.serverErrorWithTrace', {trace: traceId})
            : t('common.serverError'),
          'error',
        )
      } else if (!error.response) {
        void toast(t('common.networkError'), 'error') // 超时或断网
      }
      // 403 不在这里统一提示：页面按权限点隐藏入口，出现 403 通常是权限在操作途中被收回，由页面决定提示方式
      const serverFailed = (status ?? 0) >= 500
      return Promise.reject(
        new BizError(
          body?.code ?? (serverFailed ? SERVER_ERROR_CODE : NO_CODE),
          body?.message ??
            t(
              error.response
                ? serverFailed
                  ? 'common.serverError'
                  : 'common.requestFailed'
                : 'common.networkError',
            ),
          toErrorData(body?.data),
          status,
        ),
      )
    },
  )

  return {
    // 响应拦截器已经把 { code, message, data } 解包成 data，调用方拿到的直接是业务数据
    get: <T>(url: string, config?: AxiosRequestConfig) => http.get<T, T>(url, config) as Promise<T>,
    post: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) =>
      http.post<T, T>(url, data, config) as Promise<T>,
    put: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) =>
      http.put<T, T>(url, data, config) as Promise<T>,
    patch: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) =>
      http.patch<T, T>(url, data, config) as Promise<T>,
    delete: <T>(url: string, config?: AxiosRequestConfig) =>
      http.delete<T, T>(url, config) as Promise<T>,
    async download(url: string, config?: AxiosRequestConfig) {
      const response = await http.get<Blob, AxiosResponse<Blob>>(url, {
        ...config,
        responseType: 'blob',
      })
      const disposition = response.headers['content-disposition']
      return {
        blob: response.data,
        filename: filenameFromDisposition(typeof disposition === 'string' ? disposition : null),
      }
    },
  }
}

/** 门户：接口靠 Origin 校验防跨站请求，不需要 CSRF 令牌；401 的处理由会话逻辑登记（见 portal/composables/useSession）。 */
let handlePortalUnauthorized: (() => void) | undefined
export const portalHttp = createHttp({onUnauthorized: () => handlePortalUnauthorized?.()})

/** 登记门户 401 的处理：清空本地状态并回到验证页。 */
export function onPortalUnauthorized(handler: () => void) {
  handlePortalUnauthorized = handler
}

let handleAdminUnauthorized: ((redirect: string) => void) | undefined

/** 管理后台：非 GET 请求带 CSRF 令牌，会话过期回登录页并记下来源地址。 */
export const adminHttp = createHttp({
  csrf: true,
  onUnauthorized: () => {
    if (location.pathname.startsWith('/admin/login')) return // 登录页自己的请求不再跳转，避免循环（密码错误也是 401）
    // 带上查询串：列表页把筛选条件同步在地址栏里，重新登录后能原样恢复
    const redirect = location.pathname + location.search
    if (handleAdminUnauthorized) return handleAdminUnauthorized(redirect)
    window.location.assign(`/admin/login?redirect=${encodeURIComponent(redirect)}`)
  },
})

/** 登记后台 401 的处理：路由守卫在这里注册，用 router.replace 跳转，不整页刷新。 */
export function onAdminUnauthorized(handler: (redirect: string) => void) {
  handleAdminUnauthorized = handler
}
