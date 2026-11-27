// 后台接口：管理员、角色、权限点目录（/manage/admins/、/manage/roles/）。
import {adminHttp} from '../http'
import type {
  Admin,
  AdminCreateInput,
  AdminListQuery,
  AdminUpdateInput,
  PageData,
  PageQuery,
  PermissionCatalog,
  ResetPasswordInput,
  Role,
  RoleInput,
} from '@/types'

export const adminApi = {
  /** 管理员分页列表 */
  list: (query: AdminListQuery & PageQuery) =>
    adminHttp.get<PageData<Admin>>('/manage/admins/', {params: query}),
  create: (payload: AdminCreateInput) => adminHttp.post<Admin>('/manage/admins/', payload),
  get: (id: number) => adminHttp.get<Admin>(`/manage/admins/${id}/`),
  /** 更新显示名、角色、联系方式（管理员不提供删除） */
  update: (id: number, payload: AdminUpdateInput) =>
    adminHttp.put<Admin>(`/manage/admins/${id}/`, payload),
  /** 启用 / 禁用；不能对自己操作 */
  enable: (id: number) => adminHttp.post<Admin>(`/manage/admins/${id}/enable/`),
  disable: (id: number) => adminHttp.post<Admin>(`/manage/admins/${id}/disable/`),
  /** 重置密码：该管理员的其他会话失效 */
  resetPassword: (id: number, payload: ResetPasswordInput) =>
    adminHttp.post<null>(`/manage/admins/${id}/reset-password/`, payload),
  /** 角色列表，不分页 */
  listRoles: () => adminHttp.get<Role[]>('/manage/roles/'),
  createRole: (payload: RoleInput) => adminHttp.post<Role>('/manage/roles/', payload),
  getRole: (id: number) => adminHttp.get<Role>(`/manage/roles/${id}/`),
  updateRole: (id: number, payload: RoleInput) =>
    adminHttp.put<Role>(`/manage/roles/${id}/`, payload),
  /** 删除角色：内置角色不可删；仍有管理员使用时不可删 */
  deleteRole: (id: number) => adminHttp.delete<null>(`/manage/roles/${id}/`),
  /** 权限点目录（按模块分组），供权限树渲染 */
  permissionCatalog: () => adminHttp.get<PermissionCatalog>('/manage/roles/permissions/'),
} as const
