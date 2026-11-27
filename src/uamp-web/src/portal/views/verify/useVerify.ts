// 授权验证页的全部逻辑：表单（见 VerifyForm.ts）、地址栏带来的提示、验证成功后去哪里。
// 由 index.vue 持有，窗口跨过断点、两份视图互换时输入的内容不丢。
import {computed, onMounted, ref, type ComputedRef, type Ref} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {i18n} from '@/i18n'
import {usePlatformStore} from '@/stores/platform'
import {usePortalSessionStore} from '@/portal/stores/session'
import {isSpaPath, safeRedirect} from '@/portal/utils/redirect'
import {useVerifyForm, type VerifyFormState} from '@/portal/components/VerifyForm/VerifyForm'
import {isVerifyReason, type VerifyReason} from '@/portal/composables/useSession'
import {PORTAL_HOME, VERIFY_PAGE} from '@/router/routes'

/** 卖点：标题 + 一句说明 */
export interface VerifyFeature {
  title: string
  desc: string
}

export interface VerifyPageState extends VerifyFormState {
  /** 页面顶部的提示：会话已超时 / 无法确认会话 / 无权访问某个应用 */
  notice: Ref<string | null>
  heroTitle: ComputedRef<string>
  heroSub: ComputedRef<string>
  features: ComputedRef<VerifyFeature[]>
}

const REASON_KEY: Record<VerifyReason, string> = {
  expired: 'portal.reason.expired',
  failed: 'portal.reason.failed',
  forbidden: 'portal.forbidden',
}

export function useVerify(): VerifyPageState {
  const route = useRoute()
  const router = useRouter()
  const t = i18n.global.t
  const session = usePortalSessionStore()
  const platform = usePlatformStore()
  const notice = ref<string | null>(null)

  // 验证后要回到的地址：只接受站内路径，由服务端再校验一次
  const form = useVerifyForm(() => {
    const raw = route.query.redirect
    return typeof raw === 'string' ? safeRedirect(raw) : null
  })

  onMounted(() => {
    // 启动时平台信息没取到的话再试一次（品牌区要用）
    void platform.load().catch(() => undefined)
    const reason: VerifyReason | null = isVerifyReason(route.query.reason)
      ? route.query.reason
      : null
    if (!reason) return
    notice.value = t(REASON_KEY[reason])
    // 提示只显示这一次：把 reason 从地址栏里去掉，刷新后不再出现
    const query = {...route.query}
    delete query.reason
    void router.replace({path: VERIFY_PAGE, query})
  })

  /** 验证成功：记下会话，进入 redirect 指定的站内地址（没有则进门户首页） */
  async function submit() {
    const result = await form.submit()
    if (!result) return null
    session.setSession(result.session)
    const target = safeRedirect(result.redirect) ?? PORTAL_HOME
    const next = target === VERIFY_PAGE ? PORTAL_HOME : target
    if (isSpaPath(next)) {
      await router.push(next)
    } else {
      // 应用的地址不是前端路由：整页跳转过去
      window.location.assign(next)
    }
    return result
  }

  return {
    ...form,
    submit,
    notice,
    heroTitle: computed(() => t('portal.verify.heroTitle')),
    heroSub: computed(() => t('portal.verify.heroSub')),
    features: computed(() => [
      {title: t('portal.verify.feat1'), desc: t('portal.verify.feat1Desc')},
      {title: t('portal.verify.feat2'), desc: t('portal.verify.feat2Desc')},
      {title: t('portal.verify.feat3'), desc: t('portal.verify.feat3Desc')},
    ]),
  }
}
