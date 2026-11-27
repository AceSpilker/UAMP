// 当前管理员：资料、权限点、菜单。侧边菜单与路由守卫用的是这里的同一份权限数据。
import {computed, ref} from 'vue'
import {defineStore} from 'pinia'
import {authApi} from '@/api/admin/auth'
import type {AdminProfile} from '@/types'

export const useUserStore = defineStore('admin-user', () => {
  const profile = ref<AdminProfile | null>(null)
  /** 本次打开页面后是否成功取过管理员信息；为 false 时路由守卫会去请求一次 */
  const loaded = ref(false)

  const isLoggedIn = computed(() => profile.value !== null)
  const isSuperuser = computed(() => profile.value?.is_superuser ?? false)
  const username = computed(() => profile.value?.username ?? '')
  const displayName = computed(() => profile.value?.display_name || profile.value?.username || '')
  /** 头像里的首字母（中文名取第一个字） */
  const initial = computed(() => Array.from(displayName.value.trim())[0]?.toUpperCase() ?? '?')
  const permissions = computed(() => new Set(profile.value?.permissions ?? []))
  const menus = computed(() => profile.value?.menus ?? [])

  /** 是否拥有某个权限点。超级管理员跳过权限点校验 */
  function hasPermission(code: string): boolean {
    return isSuperuser.value || permissions.value.has(code)
  }

  function hasAnyPermission(codes: string[]): boolean {
    return codes.some((code) => hasPermission(code))
  }

  /** 是否有某个页面的菜单项（页面键如 app.list）。后端没有下发菜单时按权限点判断的结果为准 */
  function hasMenu(key: string): boolean {
    return isSuperuser.value || menus.value.length === 0 || menus.value.includes(key)
  }

  /** 读取当前管理员信息（GET /admin/auth/me/）。401 时不触发统一跳转，由路由守卫处理 */
  async function load(): Promise<AdminProfile> {
    const data = await authApi.me({skipUnauthorized: true})
    profile.value = data
    loaded.value = true
    return data
  }

  /** 登录成功后直接写入 */
  function setProfile(data: AdminProfile) {
    profile.value = data
    loaded.value = true
  }

  function clear() {
    profile.value = null
    loaded.value = false
  }

  /** 退出：调接口，无论成功与否都清空本地状态 */
  async function logout() {
    try {
      await authApi.logout()
    } catch {
      // 接口失败也照样清空：服务端会话到时间自然会过期
    } finally {
      clear()
    }
  }

  return {
    profile,
    loaded,
    isLoggedIn,
    isSuperuser,
    username,
    displayName,
    initial,
    permissions,
    menus,
    hasPermission,
    hasAnyPermission,
    hasMenu,
    load,
    setProfile,
    clear,
    logout,
  }
})
