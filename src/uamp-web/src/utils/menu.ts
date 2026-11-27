// 侧边菜单在两端的图标与色相：每个一级菜单固定一种。PC 用 Element Plus 的图标组件，手机用 Vant 的图标名，色相是同一组。
import type {MenuIcon} from '@/types/router'

/** 一级菜单的色相（global.scss 里的 tone--* 类名） */
export const MENU_TONE: Record<MenuIcon, string> = {
  dashboard: 'indigo',
  app: 'cyan',
  auth: 'violet',
  proxy: 'amber',
  monitor: 'green',
  system: 'pink',
}

/** 手机端（Vant）每个一级菜单的图标名 */
export const MENU_VANT_ICON: Record<MenuIcon, string> = {
  dashboard: 'wap-home-o',
  app: 'apps-o',
  auth: 'lock',
  proxy: 'exchange',
  monitor: 'chart-trending-o',
  system: 'setting-o',
}
