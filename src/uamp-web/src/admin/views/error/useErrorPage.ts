// 403 / 404 两个错误页共用的逻辑：返回上一页（没有上一页时回到工作台）与回到工作台。
import {useRouter} from 'vue-router'
import {ADMIN_HOME} from '@/router/routes'

export interface ErrorPageState {
  /** 返回上一页；直接打开这个地址、没有上一页时回到工作台 */
  back: () => void
  /** 回到工作台 */
  home: () => void
}

export function useErrorPage(): ErrorPageState {
  const router = useRouter()
  return {
    back() {
      // history.state.back 是 vue-router 记下的上一页地址：有它才谈得上"返回"
      if (window.history.state?.back) router.back()
      else void router.replace(ADMIN_HOME)
    },
    home() {
      void router.replace(ADMIN_HOME)
    },
  }
}
