// 应用树（授权分配用）的数据整理：分组 → 应用。PC 的 AppTreeSelect 与手机的 AppPicker 共用。
// 树节点的键必须全树唯一，分组 id 与应用 id 可能相同，所以分组节点的键加前缀 g-；叶子（应用）节点的键就是应用 id，
// 勾选结果里只有叶子，拿到的直接是应用 id 数组。

export interface AppTreeApp {
  id: number
  name: string
  /** 停用的应用不可勾选 */
  disabled?: boolean
}

export interface AppTreeGroup {
  /** 未分组为 null */
  id: number | null
  name: string
  apps: AppTreeApp[]
}

export interface AppTreeNode {
  /** 分组：g-<id>（未分组为 g-ungrouped）；应用：应用 id */
  id: number | string
  name: string
  disabled?: boolean
  apps?: AppTreeNode[]
}

export const UNGROUPED_KEY = 'g-ungrouped'

export function buildAppTree(groups: AppTreeGroup[] | null | undefined): AppTreeNode[] {
  return (groups ?? []).map((group) => ({
    id: group.id === null ? UNGROUPED_KEY : `g-${group.id}`,
    name: group.name,
    apps: group.apps.map((app) => ({id: app.id, name: app.name, disabled: app.disabled})),
  }))
}

/** 从应用 id 数组里去掉分组节点可能混进来的键（外部传入的值不干净时） */
export function onlyAppIds(value: Array<number | string>): number[] {
  return value.filter((item): item is number => typeof item === 'number')
}
