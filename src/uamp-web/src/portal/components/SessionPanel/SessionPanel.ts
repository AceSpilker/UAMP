// 会话信息面板的状态：开关是全门户共用的一个（顶栏上的"会话信息"、手机导航栏上的头像都能打开它），所以放在模块级。
import {computed, ref, type ComputedRef, type Ref} from 'vue'
import {formatDateTime, formatDuration} from '@/composables/useLocaleFormat'
import {i18n} from '@/i18n'
import {rememberedAuthCodeMask} from '@/portal/utils/authCode'
import {useSession} from '@/portal/composables/useSession'
import type {PortalSession} from '@/types'

export interface SessionPanelState {
  /** 面板是否打开 */
  open: Ref<boolean>
  session: ComputedRef<PortalSession | null>
  name: ComputedRef<string>
  /** 头像里的首字母 */
  initial: ComputedRef<string>
  /** 授权码掩码（ABCD-****）；本标签页没验证过（会话是恢复的）时为空，不显示这一行 */
  codeMask: Ref<string>
  loggedInAt: ComputedRef<string>
  /** 会话时长（"7 天（管理员为该授权码设置）"） */
  duration: ComputedRef<string>
  /** 到期时间 */
  expiresAt: ComputedRef<string>
  /** 剩余时间 */
  remaining: ComputedRef<string>
  ip: ComputedRef<string>
  device: ComputedRef<string>
  /** 可访问的应用数与各分组的个数（"3（数据管理 2 · 办公 1）"） */
  apps: ComputedRef<string>
  /** 打开面板 */
  show: () => void
  /** 关闭面板 */
  close: () => void
  /** 退出登录（先二次确认）；确认并退出后返回 true */
  logout: () => Promise<boolean>
}

const open = ref(false)
/** 授权码掩码；sessionStorage 不响应，打开面板时刷新一次 */
const codeMask = ref('')
const t = i18n.global.t

export function useSessionPanel(): SessionPanelState {
  const {store, remainingText, logout} = useSession()

  const duration = computed(() => {
    const minutes = store.session?.duration_minutes
    if (!minutes) return ''
    return t('portal.session.durationValue', {duration: formatDuration(minutes)})
  })
  const apps = computed(() => {
    const groups = store.groups
      .map((group) => t('portal.session.groupCount', {name: group.name, count: group.apps.length}))
      .join(' · ')
    return t('portal.session.appsValue', {count: store.appCount, groups})
  })

  return {
    open,
    session: computed(() => store.session),
    name: computed(() => store.name),
    initial: computed(() => store.initial),
    codeMask,
    loggedInAt: computed(() => formatDateTime(store.session?.logged_in_at)),
    duration,
    expiresAt: computed(() => formatDateTime(store.session?.expires_at)),
    remaining: remainingText,
    ip: computed(() => store.session?.ip ?? ''),
    device: computed(() => store.session?.device ?? ''),
    apps,
    show: () => {
      codeMask.value = rememberedAuthCodeMask()
      open.value = true
    },
    close: () => {
      open.value = false
    },
    logout,
  }
}
