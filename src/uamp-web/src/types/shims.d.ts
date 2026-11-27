// 第三方包缺失的类型声明。
// Element Plus 的样式入口没有类型声明（Vant 的有）：ui/feedback.ts 按需加载样式的动态 import 需要这条声明，
// 否则 vue-tsc 报 TS7016。构建不受影响，只是类型检查过不了。
declare module 'element-plus/es/components/*/style/css'

// dayjs 的语言包（dayjs/locale/zh-cn、dayjs/locale/en）只有 JS，没有类型声明；i18n/index.ts 引入它们时需要这条
declare module 'dayjs/locale/*'
