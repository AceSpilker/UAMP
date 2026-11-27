// file: uamp-web/vite.config.ts
import {fileURLToPath, URL} from 'node:url'
import {defineConfig} from 'vite'
import vue from '@vitejs/plugin-vue'
import VueI18nPlugin from '@intlify/unplugin-vue-i18n/vite'
import Components from 'unplugin-vue-components/vite'
import {ElementPlusResolver} from 'unplugin-vue-components/resolvers'
import {VantResolver} from '@vant/auto-import-resolver'

export default defineConfig({
  base: '/', // index.html 在域名根路径；资源放在哪里由下面的 assetsDir 决定
  plugins: [
    vue(),
    VueI18nPlugin({
      // 语言包在构建时预编译，切换语言时不需要再解析。
      // 语言包按命名空间拆成 locales/<语言>/<命名空间>.json，所以这里要匹配两级目录
      include: [fileURLToPath(new URL('./src/i18n/locales/**/*.json', import.meta.url))],
    }),
    Components({
      // 两套组件库都按需引入：模板里用到哪个组件，就只打包那个组件和它的样式
      dirs: [], // 不扫描 components/ 目录：PC 与手机有同名组件（如两端的 LangSwitch），自己的组件一律显式 import
      resolvers: [ElementPlusResolver({importStyle: 'css'}), VantResolver()],
      dts: 'src/types/components.d.ts', // 组件的类型声明，提交到仓库
    }),
  ],
  resolve: {
    alias: {'@': fileURLToPath(new URL('./src', import.meta.url))}, // 项目代码里 @/ 指向 src/（与 tsconfig.json 的 paths 一致）
  },
  server: {
    port: 3006, // 门户与后台共用一个开发服务
    proxy: {'/api': {target: 'http://127.0.0.1:8000', changeOrigin: false}}, // 保留 Origin 便于后端校验
  },
  build: {
    outDir: 'dist',
    // 资源统一放在 /static/assets/ 下，/assets/ 留给接入的应用。
    // Vite 里资源的地址 = base + assetsDir + 文件名，所以不能写成 base: '/static/'：
    // 那样文件仍落在 dist/assets/，index.html 里引用的却是 /static/assets/，上线后 404。
    assetsDir: 'static/assets',
    sourcemap: false,
  },
})
