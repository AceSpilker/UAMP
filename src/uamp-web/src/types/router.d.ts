// 路由元信息。每个路由的 meta 约定为 { title, permission?, group, order, icon? }，
// 侧边菜单由路由表按权限点过滤生成，与守卫使用同一份权限数据。
import 'vue-router'

/** 后台一级菜单（分组）的键，对应语言包 menu.group.* */
export type MenuGroupKey = 'dashboard' | 'app' | 'auth' | 'proxy' | 'monitor' | 'system'

/** 菜单图标键：PC 与手机各有一张图标表，一种菜单一种颜色（见 components/pc|mobile/SideMenu） */
export type MenuIcon = MenuGroupKey

declare module 'vue-router' {
  interface RouteMeta {
    /** 语言包里的键，如 'menu.app.list'；页面标题、面包屑、手机顶栏都取自这里 */
    title: string
    /** 进入所需的权限点，如 'app:application:list'；不填表示只需要登录 */
    permission?: string
    /** 页面键，与 AdminProfile.menus 对应，如 'app.list' */
    key?: string
    /** 所属模块：门户或后台，决定走哪个守卫 */
    area?: 'portal' | 'admin'
    /** 不需要登录的页面（验证页、登录页） */
    public?: boolean
    /** 所属一级菜单（menu.group.*）；不填表示不进侧边菜单或作为顶层菜单项 */
    group?: MenuGroupKey
    /** 在所属分组里的排序 */
    order?: number
    /** 菜单图标（与分组同名） */
    icon?: MenuIcon
  }
}

export {}
