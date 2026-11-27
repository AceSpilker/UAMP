// 后台接口：代理规则、冲突检测、目标连通性预检（/manage/proxy-rules/）。
import {adminHttp} from '../http'
import type {
  ConflictCheckInput,
  ConflictCheckResult,
  PageData,
  PageQuery,
  Precheck,
  PrecheckInput,
  ProxyRule,
  ProxyRuleInput,
  ProxyRuleListQuery,
  ProxyRuleSaveResult,
} from '@/types'

export const proxyRuleApi = {
  list: (query: ProxyRuleListQuery & PageQuery) =>
    adminHttp.get<PageData<ProxyRule>>('/manage/proxy-rules/', {params: query}),
  /** 为已有应用追加一条路径规则。保存时后端会做冲突检测与目标地址校验 */
  create: (payload: ProxyRuleInput) =>
    adminHttp.post<ProxyRuleSaveResult>('/manage/proxy-rules/', payload),
  get: (id: number) => adminHttp.get<ProxyRule>(`/manage/proxy-rules/${id}/`),
  update: (id: number, payload: ProxyRuleInput) =>
    adminHttp.put<ProxyRuleSaveResult>(`/manage/proxy-rules/${id}/`, payload),
  /** 逻辑删除：内容保留在配置历史里，需要重新发布才在 Nginx 上生效 */
  remove: (id: number) => adminHttp.delete<null>(`/manage/proxy-rules/${id}/`),
  /** 启用时后端重新执行冲突检测 */
  enable: (id: number) => adminHttp.post<ProxyRule>(`/manage/proxy-rules/${id}/enable/`),
  disable: (id: number) => adminHttp.post<ProxyRule>(`/manage/proxy-rules/${id}/disable/`),
  /** 表单输入时的实时冲突检测；同时返回目标是否在允许网段内 */
  checkConflicts: (payload: ConflictCheckInput) =>
    adminHttp.post<ConflictCheckResult>('/manage/proxy-rules/check-conflicts/', payload),
  /** 目标连通性预检 */
  precheck: (payload: PrecheckInput) =>
    adminHttp.post<Precheck>('/manage/proxy-rules/precheck/', payload),
} as const
