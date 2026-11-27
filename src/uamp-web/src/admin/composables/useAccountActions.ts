// 顶栏右侧"当前管理员"菜单里的三件事：个人信息、修改密码、退出登录。PC 的下拉菜单与手机导航弹层共用这一份。
import {ref, type Ref} from 'vue'
import {useRouter} from 'vue-router'
import {i18n} from '@/i18n'
import {confirm} from '@/ui/feedback'
import {useAdminAppStore} from '@/admin/stores/app'
import {useUserStore} from '@/admin/stores/user'
import {ADMIN_LOGIN} from '@/router/routes'
import {useChangePassword, type ChangePasswordState} from './useChangePassword'

export interface AccountActions {
  user: ReturnType<typeof useUserStore>
  /** 个人信息弹层 */
  profileOpen: Ref<boolean>
  /** 修改密码的表单逻辑（弹层开关在它的 open 里） */
  password: ChangePasswordState
  loggingOut: Ref<boolean>
  /** 退出登录：先二次确认，再调接口并回到登录页 */
  logout: () => Promise<void>
}

export function useAccountActions(): AccountActions {
  const t = i18n.global.t
  const router = useRouter()
  const user = useUserStore()
  const app = useAdminAppStore()
  const profileOpen = ref(false)
  const password = useChangePassword()
  const loggingOut = ref(false)

  async function logout(): Promise<void> {
    const ok = await confirm({
      title: t('common.logout'),
      message: t('common.logoutConfirm'),
      confirmText: t('common.logout'),
      cancelText: t('common.cancel'),
      danger: true,
    })
    if (!ok) return
    loggingOut.value = true
    try {
      await user.logout() // 接口失败也照样清空本地状态
    } finally {
      loggingOut.value = false
    }
    app.stopPolling()
    await router.replace({path: ADMIN_LOGIN})
  }

  return {user, profileOpen, password, loggingOut, logout}
}
