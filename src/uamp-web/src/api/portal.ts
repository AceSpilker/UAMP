// 门户接口：平台公开信息、验证、会话、自动续期、退出、应用菜单。
// 身份靠 uamp_session Cookie，不需要 CSRF 令牌。
import {portalHttp} from './http'
import type {
  PlatformInfo,
  PortalMenu,
  PortalRenewResult,
  PortalSession,
  PortalVerifyResult,
} from '@/types'

export const portalApi = {
  /** 平台公开信息（匿名）：名称、Logo、默认语言、两项备案号 */
  platform: () => portalHttp.get<PlatformInfo>('/portal/platform/', {timeout: 5000}),
  /** 验证授权码并创建会话。redirect 是验证后要去的站内路径，由服务端校验；不带时返回 /portal */
  verify: (code: string, redirect?: string | null) =>
    portalHttp.post<PortalVerifyResult>(
      '/portal/verify/',
      {code},
      {
        params: redirect ? {redirect} : undefined,
        skipUnauthorized: true, // 验证失败也是 401：那是输错了授权码，不是会话过期，不能触发回验证页
      },
    ),
  /** 当前会话；无会话返回 401（20011）。请求本身算一次活动 */
  session: (config?: {skipUnauthorized?: boolean}) =>
    portalHttp.get<PortalSession>('/portal/session/', config),
  /** 自动续期心跳，返回新的过期时间 */
  renew: () => portalHttp.post<PortalRenewResult>('/portal/renew/'),
  /** 退出，清除 Cookie */
  logout: () => portalHttp.post<null>('/portal/logout/', undefined, {skipUnauthorized: true}),
  /** 应用菜单，按分组组织；只包含当前授权码可访问的应用 */
  apps: () => portalHttp.get<PortalMenu>('/portal/apps/'),
} as const
