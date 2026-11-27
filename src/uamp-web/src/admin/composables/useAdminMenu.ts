// 后台的侧边菜单：由路由表生成，再按当前管理员的权限点过滤。
// 与路由守卫用的是同一份权限数据（stores/user.ts），不存在"菜单里看得到但进不去"的情况。
import {computed, type ComputedRef} from 'vue'
import {useRouter} from 'vue-router'
import type {RouteRecordRaw} from 'vue-router'
import {useUserStore} from '@/admin/stores/user'
import type {MenuGroupKey, MenuIcon} from '@/types/router'

export interface AdminMenuItem {
  /** 页面键（路由 meta.key，与接口下发的 menus 对应） */
  key: string
  /** 路由地址 */
  path: string
  /** 语言包键 */
  title: string
  /** 进入所需的权限点；没有表示只需要登录 */
  permission?: string
}

export interface AdminMenuGroup {
  key: MenuGroupKey
  /** 语言包键 */
  title: string
  icon: MenuIcon
  /** 该一级菜单下的页面，按 meta.order 升序 */
  items: AdminMenuItem[]
}

/** 一级菜单的顺序 */
export const MENU_GROUP_ORDER: MenuGroupKey[] = [
  'dashboard',
  'app',
  'auth',
  'proxy',
  'monitor',
  'system',
]

/** 一级菜单的标题（语言包键） */
export const GROUP_TITLE: Record<MenuGroupKey, string> = {
  dashboard: 'menu.group.dashboard',
  app: 'menu.group.app',
  auth: 'menu.group.auth',
  proxy: 'menu.group.proxy',
  monitor: 'menu.group.monitor',
  system: 'menu.group.system',
}

/** 每个一级菜单固定一种图标；键与路由 meta.group、meta.icon 用的是同一组值 */
export const GROUP_ICON: Record<MenuGroupKey, MenuIcon> = {
  dashboard: 'dashboard',
  app: 'app',
  auth: 'auth',
  proxy: 'proxy',
  monitor: 'monitor',
  system: 'system',
}

/** 从路由表里取出后台页面的记录：/admin 这一组路由的 children */
export function adminPageRoutes(routes: RouteRecordRaw[]): RouteRecordRaw[] {
  const root = routes.find((r) => r.path === '/admin')
  return ((root?.children ?? []) as RouteRecordRaw[]).filter(
    (r) => r.meta?.group && r.meta.title && r.meta.key,
  )
}

/** 生成全部一级菜单（过滤权限之前）。没有 meta.group 的页面（登录、403、404）不在菜单里 */
export function buildAdminMenu(routes: RouteRecordRaw[]): AdminMenuGroup[] {
  const pages = adminPageRoutes(routes)
  const byOrder = new Map(
    pages.map((r, index) => [r.meta?.key ?? String(index), r.meta?.order ?? index]),
  )
  const itemsOf = (group: MenuGroupKey): AdminMenuItem[] =>
    pages
      .filter((r) => r.meta?.group === group)
      .map((r) => ({
        key: r.meta?.key ?? '',
        path: r.path.startsWith('/') ? r.path : `/admin/${r.path}`,
        title: r.meta?.title ?? '',
        permission: r.meta?.permission,
      }))
      .sort((a, b) => (byOrder.get(a.key) ?? 0) - (byOrder.get(b.key) ?? 0))
  return MENU_GROUP_ORDER.map((key) => ({
    key,
    title: GROUP_TITLE[key],
    icon: GROUP_ICON[key],
    items: itemsOf(key),
  }))
}

/** 当前管理员能看到的菜单：没有权限点的页面不出现，一个页面都没有的一级菜单整体不出现 */
export function useAdminMenu(): ComputedRef<AdminMenuGroup[]> {
  const router = useRouter()
  const user = useUserStore()
  return computed(() => {
    void user.permissions // 权限变化时重新过滤
    return buildAdminMenu(router.options.routes as RouteRecordRaw[])
      .map((group) => ({
        ...group,
        items: group.items.filter(
          (item) => !item.permission || user.hasPermission(item.permission),
        ),
      }))
      .filter((group) => group.items.length > 0)
  })
}
