import {computed} from 'vue'
import {useUserStore} from '@/admin/stores/user'

/** 当前管理员的权限判断，数据来自用户状态（GET /admin/auth/me/），与侧边菜单、路由守卫用的是同一份 */
export function usePermission() {
  const user = useUserStore()
  return {
    /** 是否超级管理员（跳过权限点校验） */
    isSuperuser: computed(() => user.isSuperuser),
    /** 是否拥有某个权限点 */
    can: (code: string): boolean => user.hasPermission(code),
    /** 是否拥有其中任意一个权限点 */
    canAny: (codes: string[]): boolean => user.hasAnyPermission(codes),
  }
}
