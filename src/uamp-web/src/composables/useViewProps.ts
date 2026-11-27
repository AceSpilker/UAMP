// 页面约定：index.vue 用 v-bind="state" 把页面状态（use<Page>.ts 的返回值，里面是一个个 ref）交给 Pc.vue / Mobile.vue。
// Vue 不会在 v-bind 时解包 ref，所以视图收到的 props 里每个字段都还是 ref 对象；视图用这个函数包一层 reactive：
//   读：自动解包，模板里写 state.keyword 就是对应的字符串；
//   写：state.keyword = 'x' 会写回到原来的 ref（或可写的 computed），页面逻辑随之更新。
import {reactive, type UnwrapRef} from 'vue'

/** 去掉 props 上的 readonly：视图里可以改（改了会写回到页面的 ref 上） */
type Mutable<T> = {-readonly [K in keyof T]: T[K]}

/** 视图里拿到的状态：每个字段都是解包后的值 */
export type ViewState<T extends object> = UnwrapRef<Mutable<T>>

/**
 * 视图里把页面传进来的状态包成可读写的响应式对象。
 * 用法：const props = defineProps<AppListState>(); const state = useViewProps(props)
 */
export function useViewProps<T extends object>(props: T): ViewState<T> {
  // 必须先浅拷贝成普通对象：props 本身是浅响应代理，reactive() 对它原样返回，
  // 里面的 ref 不会被解包，state.features 这类字段就会把裸 ComputedRef 传给子组件。
  // 拷贝后 reactive 深代理：读自动解包 ref，写直接落到原来的 ref 上（回写语义不变）。
  return reactive({...props}) as ViewState<T>
}
