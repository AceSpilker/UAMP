// 后台接口：Nginx 运行状态、配置预览、校验、发布、回滚、历史、重载、错误日志（/manage/nginx/）。
import {adminHttp} from '../http'
import type {
  CurrentConfig,
  ErrorLog,
  HistoryDetail,
  HistoryDiff,
  HistoryItem,
  HistoryListQuery,
  NginxStatus,
  PageData,
  PageQuery,
  Preview,
  PublishInput,
  PublishResult,
  ReloadResult,
  RollbackInput,
  ValidateInput,
  ValidateResult,
} from '@/types'

export const nginxApi = {
  /** 运行状态、当前生效版本、待发布变更数、Agent 是否可达、是否漂移 */
  status: () => adminHttp.get<NginxStatus>('/manage/nginx/status/'),
  /** 按当前规则生成预览（不调用 Agent）：内容、规则指纹、变更清单、冲突与连通性预检 */
  preview: () => adminHttp.post<Preview>('/manage/nginx/config/preview/', {}),
  /** 校验（后端内容自检 + Agent 暂存校验）。rulesHash 取自预览 */
  validate: (payload: ValidateInput) =>
    adminHttp.post<ValidateResult>('/manage/nginx/config/validate/', payload),
  /** 发布。规则指纹不一致时返回 30009，需要重新预览 */
  publish: (payload: PublishInput) =>
    adminHttp.post<PublishResult>('/manage/nginx/config/publish/', payload),
  /** 回滚到成功且非当前的版本；只能回滚到"历史版本"里列出的版本 */
  rollback: (payload: RollbackInput) =>
    adminHttp.post<PublishResult>('/manage/nginx/config/rollback/', payload),
  /** 线上生效的片段内容与漂移标记 */
  currentConfig: () => adminHttp.get<CurrentConfig>('/manage/nginx/config/current/'),
  /** 发布记录（全部尝试）分页列表 */
  history: (query?: HistoryListQuery & PageQuery) =>
    adminHttp.get<PageData<HistoryItem>>('/manage/nginx/config/history/', {params: query}),
  /** 版本详情：含完整内容、校验输出、分步结果 */
  historyDetail: (id: number) =>
    adminHttp.get<HistoryDetail>(`/manage/nginx/config/history/${id}/`),
  /** 与另一版本对比，按规则粒度返回新增、修改、移除 */
  historyDiff: (id: number, against: number) =>
    adminHttp.get<HistoryDiff>(`/manage/nginx/config/history/${id}/diff/`, {params: {against}}),
  /** 重载当前配置（不改变文件） */
  reload: () => adminHttp.post<ReloadResult>('/manage/nginx/reload/', {}),
  /** 错误日志尾部。lines 默认 200，最大 1000 */
  errorLog: (lines?: number) =>
    adminHttp.get<ErrorLog>('/manage/nginx/error-log/', {params: lines ? {lines} : undefined}),
} as const
