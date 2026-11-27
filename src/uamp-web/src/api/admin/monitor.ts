// 后台接口：健康检查汇总、单应用的检查记录、Nginx 状态详情（/manage/monitor/）。
import {adminHttp} from '../http'
import type {
  AppsHealth,
  HealthRecord,
  HealthRecordQuery,
  NginxStatus,
  PageData,
  PageQuery,
} from '@/types'

export const monitorApi = {
  /** 全部启用应用的健康状态汇总，异常在前。forceRefresh 为 true 时跳过缓存 */
  appsHealth: (forceRefresh = false) =>
    adminHttp.get<AppsHealth>('/manage/monitor/apps/health/', {
      params: forceRefresh ? {force_refresh: true} : undefined,
    }),
  /** 单应用的检查记录（趋势），分页 */
  healthRecords: (appId: number, query: HealthRecordQuery & PageQuery) =>
    adminHttp.get<PageData<HealthRecord>>(`/manage/monitor/apps/${appId}/health-records/`, {
      params: query,
    }),
  /** Nginx 状态详情：master 与 worker、启动时间、最近重载、片段文件信息 */
  nginx: () => adminHttp.get<NginxStatus>('/manage/monitor/nginx/'),
} as const
