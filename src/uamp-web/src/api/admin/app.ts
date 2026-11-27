// 后台接口：应用、分组、门户菜单、图标探测与上传（/manage/apps/、/manage/app-groups/、/manage/portal-menus/）。
import {adminHttp} from '../http'
import type {
  AppDetail,
  AppGroup,
  AppGroupInput,
  AppInput,
  AppListQuery,
  Application,
  AppSaveResult,
  CheckHealthResult,
  GroupSortInput,
  IconProbeResult,
  IconUploadResult,
  PageData,
  PageQuery,
  PortalMenuConfig,
  PortalMenuSaveInput,
} from '@/types'

export const appApi = {
  /** 应用分页列表（含主规则的接入字段、健康摘要、图标） */
  listApps: (query: AppListQuery & PageQuery) =>
    adminHttp.get<PageData<Application>>('/manage/apps/', {params: query}),
  /** 新增应用与主代理规则；规则初始为"待发布"。返回里带 precheck（目标连通性预检，仅为提示） */
  createApp: (payload: AppInput) => adminHttp.post<AppSaveResult>('/manage/apps/', payload),
  /** 应用详情，含该应用的全部规则 */
  getApp: (id: number) => adminHttp.get<AppDetail>(`/manage/apps/${id}/`),
  /** 更新业务字段与主规则；code 忽略（不可修改） */
  updateApp: (id: number, payload: AppInput) =>
    adminHttp.put<AppSaveResult>(`/manage/apps/${id}/`, payload),
  /** 逻辑删除：连带停用规则、移除授权关联。需要二次确认并列出影响范围 */
  deleteApp: (id: number) => adminHttp.delete<null>(`/manage/apps/${id}/`),
  enableApp: (id: number) => adminHttp.post<Application>(`/manage/apps/${id}/enable/`),
  disableApp: (id: number) => adminHttp.post<Application>(`/manage/apps/${id}/disable/`),
  /** 立即执行一次健康检查 */
  checkHealth: (id: number) =>
    adminHttp.post<CheckHealthResult>(`/manage/apps/${id}/check-health/`),
  /** 立即探测一次图标（同步执行）。探测不到返回 200 与失败状态，不算接口错误 */
  probeIcon: (id: number) => adminHttp.post<IconProbeResult>(`/manage/apps/${id}/icon/probe/`),
  /** 上传图标（multipart，字段名 file；PNG / JPEG / SVG，≤ 256 KB），来源记为 manual */
  uploadIcon: (id: number, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return adminHttp.post<IconUploadResult>(`/manage/apps/${id}/icon/upload/`, form, {
      headers: {'Content-Type': 'multipart/form-data'},
    })
  },
  /** 分组列表，不分页，按 sort 升序 */
  listGroups: () => adminHttp.get<AppGroup[]>('/manage/app-groups/'),
  createGroup: (payload: AppGroupInput) => adminHttp.post<AppGroup>('/manage/app-groups/', payload),
  getGroup: (id: number) => adminHttp.get<AppGroup>(`/manage/app-groups/${id}/`),
  updateGroup: (id: number, payload: AppGroupInput) =>
    adminHttp.put<AppGroup>(`/manage/app-groups/${id}/`, payload),
  /** 删除分组：组内须无应用；内置分组不可删 */
  deleteGroup: (id: number) => adminHttp.delete<null>(`/manage/app-groups/${id}/`),
  /** 批量调整分组排序 */
  sortGroups: (payload: GroupSortInput) => adminHttp.put<null>('/manage/app-groups/sort/', payload),
  /** 门户菜单配置：分组到应用的树，含未分组的应用 */
  getPortalMenu: () => adminHttp.get<PortalMenuConfig>('/manage/portal-menus/'),
  /** 批量保存门户菜单的排序与显隐 */
  savePortalMenu: (payload: PortalMenuSaveInput) =>
    adminHttp.put<null>('/manage/portal-menus/', payload),
} as const
