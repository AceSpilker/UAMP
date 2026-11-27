// ESLint 平铺配置（flat config）：ESLint + vue + typescript-eslint + prettier + @intlify/eslint-plugin-vue-i18n
// 约定见前端工程结构"开发与构建"：界面文案全部走语言包，模板里直接写中文会报错（no-raw-text）。
import js from '@eslint/js'
import globals from 'globals'
import tseslint from 'typescript-eslint'
import pluginVue from 'eslint-plugin-vue'
import vueParser from 'vue-eslint-parser'
import vueI18n from '@intlify/eslint-plugin-vue-i18n'
import eslintPluginPrettierRecommended from 'eslint-plugin-prettier/recommended'

/** 语言包目录：locales/<语言>/<命名空间>.json，语言取自路径里的那一级目录 */
const LOCALE_DIR = 'src/i18n/locales/**/*.json'
const LOCALE_PATTERN = '[\\\\/]locales[\\\\/](?<locale>[^\\\\/]+)[\\\\/]'

/**
 * 项目自己的规则 no-raw-cjk：脚本里不直接写界面文案。
 * 模板里的中文由 @intlify/vue-i18n/no-raw-text 报错；脚本里的中文字符串（含中文标点）由这条规则报错，提醒改用 t()。
 * 注释不检查；测试文件里的中文夹具另在下方关闭这条规则。
 */
const noRawCjk = {
  meta: {
    type: 'problem',
    schema: [],
    messages: {
      rawCjk: "脚本里不要直接写界面文案 '{{text}}'，改用 t() 取语言包里的键。",
    },
  },
  create(context) {
    // 中日韩统一表意文字与常用的中文标点
    const CJK =
      /[\u3400-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef\u2018\u2019\u201c\u201d\u2026]/u // 间隔号（·）是中性的标点，列表分隔会用到，不算文案
    const check = (node, value) => {
      if (typeof value !== 'string' || !CJK.test(value)) return
      context.report({node, messageId: 'rawCjk', data: {text: value.trim().slice(0, 30)}})
    }
    return {
      Literal: (node) => check(node, node.value),
      TemplateLiteral: (node) => check(node, node.quasis.map((q) => q.value.cooked).join('')),
    }
  },
}

/** 模板里允许原样出现的文本：标点、数字、单位与品牌缩写 */
const RAW_TEXT_IGNORE =
  '^(?:[\\s\\d\\-–—·•…→←↑↓/\\\\|:：.,，。、()（）\\[\\]【】<>«»%+*=#~\'"“”‘’!?！？]*|(?:EN|UAMP|ICP|v\\d+|Nginx))$'

export default tseslint.config(
  {
    ignores: [
      'dist/**',
      'node_modules/**',
      'coverage/**',
      'pnpm-lock.yaml',
      // 由 unplugin-vue-components 生成，不参与 lint 与格式化
      'src/types/components.d.ts',
      // JSON / YAML 只检查语言包，其余（package.json、tsconfig.json 等）交给各自的工具
      '**/*.json',
      '**/*.yaml',
      '**/*.yml',
      '!src/i18n/locales/**',
    ],
  },
  js.configs.recommended,
  tseslint.configs.base,
  ...tseslint.configs.recommended,
  ...pluginVue.configs['flat/recommended'],
  eslintPluginPrettierRecommended,
  // 语言包用 JSON 解析器读取，valid-message-syntax 才能检查每条文案的写法
  ...vueI18n.configs['flat/base'],
  {
    name: 'uamp/defaults',
    // 只管脚本文件：语言包 JSON 走下面的 vue-i18n 规则
    files: ['**/*.{js,mjs,cjs,ts,mts,cts,tsx,vue}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {...globals.browser},
    },
    rules: {
      eqeqeq: ['error', 'always'],
      'no-console': ['error', {allow: ['warn', 'error']}],
      '@typescript-eslint/consistent-type-imports': 'error',
      '@typescript-eslint/no-unused-vars': [
        'error',
        {argsIgnorePattern: '^_', varsIgnorePattern: '^_', caughtErrorsIgnorePattern: '^_'},
      ],
      // 页面与组件按设计文档的目录约定命名（index.vue、Pc.vue、Mobile.vue、Brand/Brand.vue），不强制多单词名
      'vue/multi-word-component-names': 'off',
    },
  },
  {
    name: 'uamp/vue',
    files: ['**/*.vue'],
    languageOptions: {
      parser: vueParser,
      parserOptions: {
        // <script lang="ts"> 交给 TypeScript 解析器
        parser: tseslint.parser,
        ecmaVersion: 'latest',
        sourceType: 'module',
        extraFileExtensions: ['.vue'],
      },
    },
  },
  {
    name: 'uamp/i18n',
    // 语言包 JSON 也要带上这组 settings，valid-message-syntax 才知道自己在检查哪个语言
    files: ['**/*.{js,mjs,ts,vue,json}'],
    settings: {
      'vue-i18n': {
        localeDir: {pattern: LOCALE_DIR, localeKey: 'path', localePattern: LOCALE_PATTERN},
        messageSyntaxVersion: '^11.0.0',
      },
    },
    rules: {
      // 模板里不直接写界面文案；组件上承载文案的属性（label、placeholder…）同样检查
      '@intlify/vue-i18n/no-raw-text': [
        'error',
        {
          ignorePattern: RAW_TEXT_IGNORE,
          ignoreText: ['EN', 'UAMP', 'ICP'],
          attributes: {
            // 键匹配标签名：所有组件上承载文案的静态属性
            '/.+/': [
              'label',
              'placeholder',
              'title',
              'alt',
              'content',
              'text',
              'description',
              'active-text',
              'inactive-text',
              'loading-text',
              'success-text',
              'confirm-button-text',
              'cancel-button-text',
              'empty-text',
              'error-message',
              'cancel-text',
            ],
          },
        },
      ],
      // t('…') 的键必须在语言包里存在（动态拼接的键不检查）
      '@intlify/vue-i18n/no-missing-keys': 'error',
    },
  },
  {
    name: 'uamp/i18n/messages',
    files: ['src/i18n/locales/**/*.json'],
    rules: {
      // 构建时语言包会被预编译，写法有误（未转义的 @、{、} 等）在这里就报出来
      '@intlify/vue-i18n/valid-message-syntax': 'error',
    },
  },
  {
    name: 'uamp/no-raw-cjk',
    files: ['src/**/*.{ts,vue}'],
    ignores: ['src/**/*.test.ts', 'src/**/*.spec.ts'],
    plugins: {uamp: {rules: {'no-raw-cjk': noRawCjk}}},
    rules: {'uamp/no-raw-cjk': 'error'},
  },
  {
    name: 'uamp/node',
    files: [
      'vite.config.ts',
      'vitest.config.ts',
      'scripts/**/*.{js,mjs}',
      'eslint.config.js',
      'stylelint.config.mjs',
    ],
    languageOptions: {globals: {...globals.node}},
    rules: {
      // 检查脚本要把结果打印到终端
      'no-console': ['error', {allow: ['warn', 'error', 'log']}],
    },
  },
  {
    name: 'uamp/tests',
    files: ['tests/**/*.ts', 'src/**/*.test.ts', 'src/**/*.spec.ts'],
    languageOptions: {globals: {...globals.node}},
  },
)
