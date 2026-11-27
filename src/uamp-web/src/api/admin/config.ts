// 后台接口：系统参数、工作台统计（/manage/configs/、/manage/dashboard/overview/）。
import {adminHttp} from '../http'
import type {ConfigGroup, ConfigSaveInput, Dashboard} from '@/types'

export const configApi = {
  /** 全部参数，按分组返回；含类型、说明、是否只读 */
  list: () => adminHttp.get<{groups: ConfigGroup[]}>('/manage/configs/'),
  /** 批量保存。逐项校验类型与取值范围，一项不合法则整批不保存；保存后缓存立即失效 */
  save: (payload: ConfigSaveInput) => adminHttp.put<null>('/manage/configs/', payload),
  /** 工作台统计：应用、授权码、Nginx 状态、最近发布、异常应用、提醒。登录即可访问 */
  dashboardOverview: () => adminHttp.get<Dashboard>('/manage/dashboard/overview/'),
} as const
