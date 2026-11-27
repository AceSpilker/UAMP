// Vitest 配置：在 vite.config.ts 的基础上加上测试选项（路径别名、JSON 语言包的预编译等插件直接复用）。
import {fileURLToPath, URL} from 'node:url'
import {defineConfig, mergeConfig} from 'vitest/config'
import viteConfig from './vite.config'

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      // happy-dom：工具函数与 composables 需要一个轻量的 DOM（matchMedia、localStorage 由各测试自己准备）
      environment: 'happy-dom',
      include: ['src/**/*.test.ts'],
      restoreMocks: true,
    },
    resolve: {
      alias: [{find: '@', replacement: fileURLToPath(new URL('./src', import.meta.url))}],
    },
  }),
)
