// 路由表：门户与后台分两组，各用各的布局；兜底路由回到验证页。
// 路由全部静态声明，不区分端：同一个地址在 PC 与手机上是同一个页面，由各页面自己的 index.vue 选端。
// meta.title 是语言包键；meta.permission 是进入所需的权限点；meta.key 是页面键，与接口下发的 menus 对应；
// meta.group / meta.order / icon 决定它在侧边菜单的哪一组、排第几、用哪种图标。
import type {RouteRecordRaw} from 'vue-router'

export const VERIFY_PAGE = '/'
export const PORTAL_HOME = '/portal'
export const ADMIN_HOME = '/admin/dashboard'
export const ADMIN_LOGIN = '/admin/login'
export const ADMIN_FORBIDDEN = '/admin/403'
export const ADMIN_NOT_FOUND = '/admin/404'

/** 门户：验证页与首页 */
const portalRoutes: RouteRecordRaw[] = [
  {
    path: VERIFY_PAGE,
    component: () => import('@/portal/layouts/BlankLayout.vue'),
    meta: {area: 'portal', public: true, title: 'portal.verify.title'},
    children: [
      {
        path: '',
        name: 'portal-verify',
        component: () => import('@/portal/views/verify/index.vue'),
        meta: {title: 'portal.verify.title'},
      },
    ],
  },
  {
    path: PORTAL_HOME,
    component: () => import('@/portal/layouts/index.vue'),
    meta: {area: 'portal', title: 'brand.portal'},
    children: [
      {
        path: '',
        name: 'portal-home',
        component: () => import('@/portal/views/portal/index.vue'),
        meta: {title: 'brand.portal'},
      },
    ],
  },
]

/** 后台：登录页（空白布局，不需要登录） */
const adminPublicRoutes: RouteRecordRaw[] = [
  {
    path: ADMIN_LOGIN,
    component: () => import('@/admin/layouts/BlankLayout.vue'),
    meta: {area: 'admin', public: true, title: 'login.title'},
    children: [
      {
        path: '',
        name: 'admin-login',
        component: () => import('@/admin/views/login/index.vue'),
        meta: {title: 'login.title'},
      },
    ],
  },
]

/**
 * 后台的 18 个菜单页面与两个错误页，都挂在 /admin 下、用后台外壳。
 * 每个页面的四个文件（index.vue、Pc.vue、Mobile.vue、use<Page>.ts）由各页面自己实现，这里只做懒加载引用。
 */
const adminPageRoutes: RouteRecordRaw[] = [
  // 工作台：登录即可访问
  {
    path: 'dashboard',
    name: 'dashboard',
    component: () => import('@/admin/views/dashboard/index.vue'),
    meta: {
      title: 'menu.dashboard',
      key: 'dashboard',
      group: 'dashboard',
      icon: 'dashboard',
      order: 0,
    },
  },
  // 应用管理
  {
    path: 'app/list',
    name: 'app.list',
    component: () => import('@/admin/views/app/list/index.vue'),
    meta: {
      title: 'menu.app.list',
      permission: 'app:application:list',
      key: 'app.list',
      group: 'app',
      icon: 'app',
      order: 10,
    },
  },
  {
    path: 'app/group',
    name: 'app.group',
    component: () => import('@/admin/views/app/group/index.vue'),
    meta: {
      title: 'menu.app.group',
      permission: 'app:group:list',
      key: 'app.group',
      group: 'app',
      icon: 'app',
      order: 20,
    },
  },
  {
    path: 'app/menu',
    name: 'app.menu',
    component: () => import('@/admin/views/app/menu/index.vue'),
    meta: {
      title: 'menu.app.menu',
      permission: 'app:menu:view',
      key: 'app.menu',
      group: 'app',
      icon: 'app',
      order: 30,
    },
  },
  // 授权管理
  {
    path: 'auth/code',
    name: 'auth.code',
    component: () => import('@/admin/views/auth/code/index.vue'),
    meta: {
      title: 'menu.auth.code',
      permission: 'auth:code:list',
      key: 'auth.code',
      group: 'auth',
      icon: 'auth',
      order: 10,
    },
  },
  {
    path: 'auth/assign',
    name: 'auth.assign',
    component: () => import('@/admin/views/auth/assign/index.vue'),
    meta: {
      title: 'menu.auth.assign',
      permission: 'auth:code:assign',
      key: 'auth.assign',
      group: 'auth',
      icon: 'auth',
      order: 20,
    },
  },
  {
    path: 'auth/usage',
    name: 'auth.usage',
    component: () => import('@/admin/views/auth/usage/index.vue'),
    meta: {
      title: 'menu.auth.usage',
      permission: 'auth:usage:list',
      key: 'auth.usage',
      group: 'auth',
      icon: 'auth',
      order: 30,
    },
  },
  // 代理管理
  {
    path: 'proxy/rule',
    name: 'proxy.rule',
    component: () => import('@/admin/views/proxy/rule/index.vue'),
    meta: {
      title: 'menu.proxy.rule',
      permission: 'proxy:rule:list',
      key: 'proxy.rule',
      group: 'proxy',
      icon: 'proxy',
      order: 10,
    },
  },
  {
    path: 'proxy/nginx',
    name: 'proxy.nginx',
    component: () => import('@/admin/views/proxy/nginx/index.vue'),
    meta: {
      title: 'menu.proxy.nginx',
      permission: 'nginx:config:view',
      key: 'proxy.nginx',
      group: 'proxy',
      icon: 'proxy',
      order: 20,
    },
  },
  {
    path: 'proxy/publish',
    name: 'proxy.publish',
    component: () => import('@/admin/views/proxy/publish/index.vue'),
    meta: {
      title: 'menu.proxy.publish',
      permission: 'nginx:config:view',
      key: 'proxy.publish',
      group: 'proxy',
      icon: 'proxy',
      order: 30,
    },
  },
  {
    path: 'proxy/history',
    name: 'proxy.history',
    component: () => import('@/admin/views/proxy/history/index.vue'),
    meta: {
      title: 'menu.proxy.history',
      permission: 'nginx:config:view',
      key: 'proxy.history',
      group: 'proxy',
      icon: 'proxy',
      order: 40,
    },
  },
  // 运行监控
  {
    path: 'monitor/health',
    name: 'monitor.health',
    component: () => import('@/admin/views/monitor/health/index.vue'),
    meta: {
      title: 'menu.monitor.health',
      permission: 'monitor:health:view',
      key: 'monitor.health',
      group: 'monitor',
      icon: 'monitor',
      order: 10,
    },
  },
  {
    path: 'monitor/nginx',
    name: 'monitor.nginx',
    component: () => import('@/admin/views/monitor/nginx/index.vue'),
    meta: {
      title: 'menu.monitor.nginx',
      permission: 'monitor:nginx:view',
      key: 'monitor.nginx',
      group: 'monitor',
      icon: 'monitor',
      order: 20,
    },
  },
  {
    path: 'monitor/access-log',
    name: 'monitor.access-log',
    component: () => import('@/admin/views/monitor/access-log/index.vue'),
    meta: {
      title: 'menu.monitor.access-log',
      permission: 'monitor:access-log:list',
      key: 'monitor.access-log',
      group: 'monitor',
      icon: 'monitor',
      order: 30,
    },
  },
  // 系统管理
  {
    path: 'system/admin',
    name: 'system.admin',
    component: () => import('@/admin/views/system/admin/index.vue'),
    meta: {
      title: 'menu.system.admin',
      permission: 'system:admin:list',
      key: 'system.admin',
      group: 'system',
      icon: 'system',
      order: 10,
    },
  },
  {
    path: 'system/role',
    name: 'system.role',
    component: () => import('@/admin/views/system/role/index.vue'),
    meta: {
      title: 'menu.system.role',
      permission: 'system:role:list',
      key: 'system.role',
      group: 'system',
      icon: 'system',
      order: 20,
    },
  },
  {
    path: 'system/config',
    name: 'system.config',
    component: () => import('@/admin/views/system/config/index.vue'),
    meta: {
      title: 'menu.system.config',
      permission: 'system:config:view',
      key: 'system.config',
      group: 'system',
      icon: 'system',
      order: 30,
    },
  },
  {
    path: 'system/operation-log',
    name: 'system.operation-log',
    component: () => import('@/admin/views/system/operation-log/index.vue'),
    meta: {
      title: 'menu.system.operation-log',
      permission: 'audit:operation-log:list',
      key: 'system.operation-log',
      group: 'system',
      icon: 'system',
      order: 40,
    },
  },
  // 两个错误页：登录即可访问，不在菜单里；navBack 让手机顶栏用返回箭头替代菜单按钮
  {
    path: '403',
    name: 'admin-forbidden',
    component: () => import('@/admin/views/error/403/index.vue'),
    meta: {title: 'error.forbidden.short', navBack: true},
  },
  {
    path: '404',
    name: 'admin-not-found',
    component: () => import('@/admin/views/error/404/index.vue'),
    meta: {title: 'error.notFound.short', navBack: true},
  },
]

/** 后台：其余页面共用后台外壳 */
const adminRoutes: RouteRecordRaw[] = [
  {
    path: '/admin',
    component: () => import('@/admin/layouts/index.vue'),
    redirect: ADMIN_HOME,
    meta: {area: 'admin', title: 'menu.dashboard'},
    children: adminPageRoutes,
  },
]

/** 兜底：后台下的未知地址进 404 页，其余路径回到验证页 */
const fallbackRoute: RouteRecordRaw = {
  path: '/:pathMatch(.*)*',
  name: 'not-found',
  redirect: (to) =>
    /^\/admin(?:\/|$)/.test(to.path)
      ? {path: ADMIN_NOT_FOUND, query: to.query}
      : {path: VERIFY_PAGE, query: to.query},
}

export const routes: RouteRecordRaw[] = [
  ...portalRoutes,
  ...adminPublicRoutes,
  ...adminRoutes,
  fallbackRoute,
]
