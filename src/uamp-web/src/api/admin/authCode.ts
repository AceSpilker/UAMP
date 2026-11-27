// 后台接口：授权码、重新签发、强制下线、授权分配、会话、使用记录与导出
// （/manage/auth-codes/、/manage/auth-usage/）。
import {adminHttp} from '../http'
import type {
  AuthCode,
  AuthCodeApplications,
  AuthCodeAssignResult,
  AuthCodeInput,
  AuthCodeListQuery,
  AuthCodeReissued,
  AuthCodeReissueInput,
  AuthCodesGenerated,
  AuthCodesReissueInput,
  AuthCodeUpdateInput,
  AuthUsage,
  AuthUsageQuery,
  PageData,
  PageQuery,
  SessionInfo,
  SessionListQuery,
} from '@/types'

export const authCodeApi = {
  /** 授权码分页列表，status 为实时计算的状态 */
  list: (query: AuthCodeListQuery & PageQuery) =>
    adminHttp.get<PageData<AuthCode>>('/manage/auth-codes/', {params: query}),
  /** 生成（系统生成 / 自定义）。返回的 codes 里是明文，仅此一次 */
  generate: (payload: AuthCodeInput) =>
    adminHttp.post<AuthCodesGenerated>('/manage/auth-codes/', payload),
  /** 详情（只有掩码） */
  get: (id: number) => adminHttp.get<AuthCode>(`/manage/auth-codes/${id}/`),
  /** 编辑名称、备注、有效期、上限、会话时长 */
  update: (id: number, payload: AuthCodeUpdateInput) =>
    adminHttp.put<AuthCode>(`/manage/auth-codes/${id}/`, payload),
  /** 逻辑删除，会话全部失效。确认框里要写明在线会话数 */
  remove: (id: number) => adminHttp.delete<null>(`/manage/auth-codes/${id}/`),
  enable: (id: number) => adminHttp.post<AuthCode>(`/manage/auth-codes/${id}/enable/`),
  /** 禁用：会话全部失效 */
  disable: (id: number) => adminHttp.post<AuthCode>(`/manage/auth-codes/${id}/disable/`),
  /** 调整结束时间；expire_at 传 null 为永久，早于当前时间即提前失效 */
  extend: (id: number, expireAt: string | null) =>
    adminHttp.post<AuthCode>(`/manage/auth-codes/${id}/extend/`, {expire_at: expireAt}),
  /** 重新签发：旧明文作废、会话失效；新明文仅此一次 */
  reissue: (id: number, payload: AuthCodeReissueInput) =>
    adminHttp.post<AuthCodeReissued>(`/manage/auth-codes/${id}/reissue/`, payload),
  /** 批量重新签发（只限系统生成）。结果弹窗里的"重新生成"用的就是它 */
  reissueBatch: (payload: AuthCodesReissueInput) =>
    adminHttp.post<AuthCodesGenerated>('/manage/auth-codes/reissue/', payload),
  /** 强制下线：不传 sessionId 则下线该授权码的全部会话；返回受影响会话数 */
  revokeSessions: (id: number, sessionId?: string | null) =>
    adminHttp.post<{revoked: number}>(`/manage/auth-codes/${id}/revoke-sessions/`, {
      session_id: sessionId ?? undefined,
    }),
  /** 读取已授权的应用与在线会话数 */
  getApplications: (id: number) =>
    adminHttp.get<AuthCodeApplications>(`/manage/auth-codes/${id}/applications/`),
  /** 整体替换授权的应用 */
  assignApplications: (id: number, appIds: number[]) =>
    adminHttp.put<AuthCodeAssignResult>(`/manage/auth-codes/${id}/applications/`, {
      app_ids: appIds,
    }),
  /** 该授权码的会话列表，默认只看 active */
  listSessions: (id: number, query?: SessionListQuery & PageQuery) =>
    adminHttp.get<PageData<SessionInfo>>(`/manage/auth-codes/${id}/sessions/`, {params: query}),
  /** 授权使用记录分页列表 */
  listUsage: (query: AuthUsageQuery & PageQuery) =>
    adminHttp.get<PageData<AuthUsage>>('/manage/auth-usage/', {params: query}),
  /** 按当前筛选条件导出使用记录 CSV（≤ 单次上限由后端限制） */
  exportUsage: (query: AuthUsageQuery) =>
    adminHttp.download('/manage/auth-usage/export/', {params: query}),
} as const
