// 与浏览器 DOM 打交道的几个小工具。不依赖任何组件库。

/**
 * 键盘触发点击：Enter 或空格按下时，对当前元素触发一次 click。
 * 两端的回到顶部按钮都是库渲染出来的 div（挂了 click，没有键盘支持），加上 role="button"、tabindex="0" 与这个处理函数后，
 * 键盘用户才能操作。
 */
export function pressAsClick(event: KeyboardEvent): void {
  const target = event.currentTarget
  if (target instanceof HTMLElement) target.click()
}

/** 元素是否在视口内可见（宽高都大于 0） */
export function isVisible(el: Element | null): boolean {
  if (!el) return false
  const rect = el.getBoundingClientRect()
  return rect.width > 0 && rect.height > 0
}
