// 权限点树的数据整理：把接口给的"模块 → 资源 → 权限点"目录整理成 el-tree 要的节点。
// 叶子节点的键就是权限点（如 app:application:create），模块与资源节点的键加了前缀，保证不与权限点重名。

import type {PermissionCatalog} from '@/types'

export interface PermNode {
  key: string
  label: string
  children?: PermNode[]
  /** 整棵树只读时，叶子节点全部禁用（内置的超级管理员角色不可修改） */
  disabled?: boolean
}

export function buildPermissionTree(
  catalog: PermissionCatalog | null | undefined,
  disabled = false,
): PermNode[] {
  return (catalog?.modules ?? []).map((mod) => ({
    key: `module:${mod.module}`,
    label: mod.label,
    children: mod.resources.map((res) => ({
      key: `resource:${mod.module}:${res.resource}`,
      label: res.label,
      children: res.actions.map((action) => ({key: action.code, label: action.label, disabled})),
    })),
  }))
}

/** 目录里的全部权限点（叶子节点的键） */
export function allPermissionCodes(catalog: PermissionCatalog | null | undefined): string[] {
  return (catalog?.modules ?? []).flatMap((mod) =>
    mod.resources.flatMap((res) => res.actions.map((action) => action.code)),
  )
}
