// 门户会话：恢复、剩余时间、退出登录，以及"接口返回 401 时回到验证页"的统一处理。
// 会话数据本身在 stores/session.ts 里。
import {computed} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {portalApi} from '@/api/portal'
import {onPortalUnauthorized} from '@/api/http'
import {i18n} from '@/i18n'
import {confirm} from '@/ui/feedback'
import {formatDuration, formatSpan} from '@/composables/useLocaleFormat'
import {usePortalSessionStore} from '../stores/session'

/** 回验证页的原因码，显示在验证页顶部 */
export type VerifyReason = 'expired' | 'failed' | 'forbidden'

export function isVerifyReason(value: unknown): value is VerifyReason {
  return value === 'expired' || value === 'failed' || value === 'forbidden'
}

export function useSession() {
  const store = usePortalSessionStore()
  const router = useRouter()
  const route = useRoute()
  const t = i18n.global.t

  /** 顶栏上的"剩 x 小时 x 分钟" */
  const remainingText = computed(() => formatSpan(store.remainingMs))
  /** 会话面板里的会话时长 */
  const durationText = computed(() => formatDuration(store.session?.duration_minutes))

  /** 回到验证页并带上原因；已经在验证页上时只更新地址栏 */
  function toVerify(reason: VerifyReason) {
    return router.replace({path: '/', query: {...route.query, reason}})
  }

  /** 退出登录：先二次确认；调接口后无论成功与否都清空本地状态 */
  async function logout(): Promise<boolean> {
    const ok = await confirm({
      title: t('portal.home.logoutTitle'),
      message: t('portal.home.logoutConfirm'),
      confirmText: t('portal.home.logoutButton'),
      cancelText: t('common.cancel'),
      danger: true,
    })
    if (!ok) return false
    try {
      await portalApi.logout()
    } catch {
      // 接口失败也照样清空：服务端会话到时间自然会过期
    }
    store.clear()
    await router.replace('/')
    return true
  }

  // 任意门户接口返回 401：清空本地状态并回到验证页提示"会话已超时"。
  // 每次调用都会重新登记，几个调用方注册的是同一段逻辑。
  onPortalUnauthorized(() => {
    store.clear()
    if (route.path !== '/') void toVerify('expired')
  })

  return {
    store,
    remainingText,
    durationText,
    toVerify,
    logout,
  }
}
