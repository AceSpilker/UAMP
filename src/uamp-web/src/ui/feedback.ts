// 两端与组件库之间唯一的公共出口。请求层、状态管理这些公共代码要弹提示、弹确认框时都走这里。
// 组件库按需 import()：哪一端在用就加载哪一套，手机不会因此下载 Element Plus，PC 不会下载 Vant。
import {isMobile} from '@/composables/useResponsive'

export type ToastType = 'success' | 'error' | 'info'

export interface ConfirmOptions {
  title: string
  message: string
  confirmText?: string
  cancelText?: string
  danger?: boolean // 危险操作：确认按钮标红
}

/** 轻提示。按当前端选用组件库；组件库用到时才加载，手机不会下载 Element Plus，PC 不会下载 Vant。 */
export async function toast(message: string, type: ToastType = 'success') {
  if (isMobile.value) {
    const {showSuccessToast, showFailToast, showToast} = await import('vant')
    await import('vant/es/toast/style')
    if (type === 'success') showSuccessToast(message)
    else if (type === 'error') showFailToast(message)
    else showToast(message)
    return
  }
  const {ElMessage} = await import('element-plus')
  await import('element-plus/es/components/message/style/css')
  ElMessage({message, type})
}

/** 确认框，返回 true 表示用户确认了。 */
export async function confirm(opt: ConfirmOptions): Promise<boolean> {
  // eslint-disable-next-line no-console
  if (opt.title.includes("未保存")) console.log("[dbg-confirm]", new Error().stack?.split("\n").slice(1, 6).join(" | "))
  if (isMobile.value) {
    const {showConfirmDialog} = await import('vant')
    await import('vant/es/dialog/style')
    try {
      await showConfirmDialog({
        title: opt.title,
        message: opt.message,
        confirmButtonText: opt.confirmText,
        cancelButtonText: opt.cancelText,
        confirmButtonColor: opt.danger ? '#dc2626' : undefined,
      })
      return true
    } catch {
      return false // 取消时 Vant 抛出 rejection
    }
  }
  const {ElMessageBox} = await import('element-plus')
  await import('element-plus/es/components/message-box/style/css')
  try {
    await ElMessageBox.confirm(opt.message, opt.title, {
      confirmButtonText: opt.confirmText,
      cancelButtonText: opt.cancelText,
      type: opt.danger ? 'warning' : 'info',
    })
    return true
  } catch {
    return false // 取消时 Element Plus 抛出 rejection
  }
}

/**
 * 把第一个可见的字段级错误滚动进视野并聚焦（提交校验失败后调用，帮助用户定位到出错字段）。
 * 覆盖三类红字：Element Plus 的 el-form-item__error、Vant 的 van-field__error-message、
 * 表单页手写的 .rule-form__err / .cfp__err。
 * 组件库的红字节点在当前刷新之后的下一帧才插入 DOM，所以按帧重试一小会儿，找到就滚动并聚焦。
 */
export function revealFirstError() {
  const find = () =>
    [
      ...document.querySelectorAll<HTMLElement>(
        '.el-form-item__error, .van-field__error-message, .rule-form__err, .cfp__err',
      ),
    ].find((node) => (node.textContent || '').trim() && node.offsetParent !== null)
  const step = (left: number) => {
    const el = find()
    if (el) {
      el.scrollIntoView({block: 'center', behavior: 'smooth'})
      // 顺手把焦点挪到出错的输入框（只聚焦不弹键盘：移动端等用户点了再弹）
      const field = el
        .closest('.el-form-item, .van-field, .rule-form__field, .cfgv')
        ?.querySelector('input, textarea')
      ;(field as HTMLElement | null)?.focus({preventScroll: true})
      return
    }
    if (left > 0) requestAnimationFrame(() => step(left - 1))
  }
  requestAnimationFrame(() => step(30))
}
