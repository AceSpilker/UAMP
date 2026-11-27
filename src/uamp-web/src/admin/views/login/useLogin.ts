// 后台登录页的全部逻辑：先取 CSRF 令牌、提交登录、按错误码显示失败原因、登录后回到来源地址。
// 由 index.vue 持有，窗口跨过断点、两份视图互换时输入的内容不丢。
import {computed, onMounted, ref, type ComputedRef, type Ref} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {authApi} from '@/api/admin/auth'
import {useUserStore} from '@/admin/stores/user'
import {safeAdminRedirect} from '@/admin/utils/redirect'
import {i18n} from '@/i18n'
import {errorDetail, errorText} from '@/i18n/errors'
import {ADMIN_HOME} from '@/router/routes'
import type {AuthFeature} from '@/types'

export interface LoginPageState {
  username: Ref<string>
  password: Ref<string>
  submitting: Ref<boolean>
  /** 失败原因（用户名或密码错误 / 账号已锁定 / 账号已禁用 / 当前 IP 无权访问） */
  error: Ref<string | null>
  /** 接口附加的说明（如锁定剩余时间） */
  detail: Ref<string | null>
  /** 用户名与密码都填了才能提交 */
  canSubmit: ComputedRef<boolean>
  heroTitle: ComputedRef<string>
  heroSub: ComputedRef<string>
  features: ComputedRef<AuthFeature[]>
  /** 登录成功返回 true */
  submit: () => Promise<boolean>
}

export function useLogin(): LoginPageState {
  const route = useRoute()
  const router = useRouter()
  const user = useUserStore()
  const t = i18n.global.t

  const username = ref('')
  const password = ref('')
  const submitting = ref(false)
  const error = ref<string | null>(null)
  const detail = ref<string | null>(null)
  const canSubmit = computed(() => username.value.trim() !== '' && password.value !== '')

  // CSRF 令牌：页面加载时先取一次（下发 csrftoken Cookie），提交前确保它已经到手
  let csrfReady: Promise<unknown> | null = null
  function ensureCsrf(): Promise<unknown> {
    csrfReady ??= authApi.csrf().catch(() => undefined) // 取不到也照常提交：服务端会以 40007 拒绝并提示刷新
    return csrfReady
  }
  onMounted(() => {
    void ensureCsrf()
  })

  function redirectTarget(): string | null {
    const raw = route.query.redirect
    return typeof raw === 'string' ? safeAdminRedirect(raw) : null
  }

  async function submit(): Promise<boolean> {
    if (submitting.value || !canSubmit.value) return false
    submitting.value = true
    error.value = null
    detail.value = null
    try {
      await ensureCsrf()
      const profile = await authApi.login({
        username: username.value.trim(),
        password: password.value,
      })
      user.setProfile(profile)
      // 回到来源地址（后台页面），没有则进入工作台
      await router.replace(redirectTarget() ?? ADMIN_HOME)
      return true
    } catch (err) {
      error.value = errorText(err)
      detail.value = errorDetail(err)
      return false
    } finally {
      submitting.value = false
    }
  }

  return {
    username,
    password,
    submitting,
    error,
    detail,
    canSubmit,
    heroTitle: computed(() => t('login.heroTitle')),
    heroSub: computed(() => t('login.heroSub')),
    features: computed(() => [
      {title: t('login.feat1'), desc: t('login.feat1Desc')},
      {title: t('login.feat2'), desc: t('login.feat2Desc')},
      {title: t('login.feat3'), desc: t('login.feat3Desc')},
    ]),
    submit,
  }
}
