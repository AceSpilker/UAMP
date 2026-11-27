// 后台接口：登录、登出、当前管理员、改密（/admin/auth/）。
import {adminHttp} from '../http'
import type {AdminProfile, ChangePasswordPayload, LoginPayload} from '@/types'

export const authApi = {
  /** 下发 csrftoken Cookie：登录页加载时先调用一次，之后的写请求才能带上 CSRF 头 */
  csrf: () => adminHttp.get<null>('/admin/auth/csrf/', {skipUnauthorized: true}),
  /** 登录。失败返回 40001 / 40002 / 40003 / 40006 */
  // skipUnauthorized：登录失败的 401 是"用户名或密码错误"，不是会话过期
  login: (payload: LoginPayload) =>
    adminHttp.post<AdminProfile>('/admin/auth/login/', payload, {skipUnauthorized: true}),
  /** 登出，会话立即失效 */
  logout: () => adminHttp.post<null>('/admin/auth/logout/', undefined, {skipUnauthorized: true}),
  /** 当前管理员（权限点、菜单）。未登录或会话过期返回 401（40004） */
  me: (config?: {skipUnauthorized?: boolean}) =>
    adminHttp.get<AdminProfile>('/admin/auth/me/', config),
  /** 修改密码：新密码至少 10 位且包含字母与数字；成功后其他会话失效 */
  changePassword: (payload: ChangePasswordPayload) =>
    adminHttp.put<null>('/admin/auth/password/', payload),
} as const
