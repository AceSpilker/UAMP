import {computed} from 'vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import en from 'element-plus/es/locale/lang/en'
import {currentLocale} from '@/i18n'

/** Element Plus 的语言包，随界面语言变化。写在 PC 布局的 el-config-provider 上；手机布局不引用这个文件 */
export const elementLocale = computed(() => (currentLocale() === 'en-US' ? en : zhCn))
