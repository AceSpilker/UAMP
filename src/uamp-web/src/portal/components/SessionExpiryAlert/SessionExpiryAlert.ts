// "会话即将到期"提醒条的状态：剩余不足 5 分钟时显示。下一次续期成功后过期时间被顺延，提醒条自动消失。
import {computed, reactive} from 'vue'
import {usePortalSessionStore} from '@/portal/stores/session'

export interface SessionExpiryState {
  /** 剩余不足 5 分钟时为 true；模板里 v-bind="expiry" 直接展开成布尔值 */
  visible: boolean
}

export function useSessionExpiry(): SessionExpiryState {
  const store = usePortalSessionStore()
  // 必须用 reactive 包一层：v-bind="对象" 展开时裸 ref 不会被解包，
  // 组件收到的 visible 会是一个恒真的 ref 对象，提醒条就永远显示了。
  return reactive({visible: computed(() => store.expiringSoon)})
}
