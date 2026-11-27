// 应用入口：Pinia、vue-i18n、路由。主题变量与全局样式各在这里引入一次。
import {createApp} from 'vue'
import {createPinia} from 'pinia'
import '@/styles/theme.scss'
import '@/styles/global.scss'
import {i18n} from '@/i18n'
import App from './App.vue'
import {router} from './router'

// 不做组件库的全量注册（app.use(ElementPlus) / app.use(Vant)）：模板里用到的组件由构建工具按需引入
createApp(App).use(createPinia()).use(i18n).use(router).mount('#app')
