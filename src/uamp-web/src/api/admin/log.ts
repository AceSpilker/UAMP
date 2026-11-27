// 后台接口：访问日志、操作日志与导出（/manage/logs/）。
import {adminHttp} from '../http'
import type {
  AccessLog,
  AccessLogQuery,
  OperationLog,
  OperationLogDetail,
  OperationLogQuery,
  PageData,
  PageQuery,
} from '@/types'

export const logApi = {
  /** 访问日志分页列表。时间范围必填其一：start_time + end_time，或 recent_hours（1–720） */
  accessLogs: (query: AccessLogQuery & PageQuery) =>
    adminHttp.get<PageData<AccessLog>>('/manage/logs/access/', {params: query}),
  /** 按当前筛选条件导出访问日志 CSV（单次最多 10 万行）。返回文件流 */
  exportAccess: (query: AccessLogQuery) =>
    adminHttp.download('/manage/logs/access/export/', {params: query}),
  /** 操作日志分页列表 */
  operationLogs: (query: OperationLogQuery & PageQuery) =>
    adminHttp.get<PageData<OperationLog>>('/manage/logs/operations/', {params: query}),
  /** 操作详情，含脱敏后的请求参数 */
  operationLogDetail: (id: number) =>
    adminHttp.get<OperationLogDetail>(`/manage/logs/operations/${id}/`),
} as const
