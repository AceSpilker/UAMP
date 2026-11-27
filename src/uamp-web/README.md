# uamp-web

UAMP 统一应用管理平台的前端（Vue 3 + TypeScript + Vite）：门户（授权验证、应用门户）与管理后台在同一个工程里，一起构建、部署在同一个域名下。
设计文档见 `docs/frontend-design.html`（工程结构与约定）与 `docs/ui-prototype.html`（页面原型），接口以 `src/types/index.ts` 里的类型为准。

## 开发

```bash
pnpm install          # 安装依赖
pnpm dev              # 开发服务 http://127.0.0.1:3006（门户 /，后台 /admin/），/api 代理到 127.0.0.1:8000
pnpm typecheck        # vue-tsc --noEmit
pnpm lint             # ESLint + Prettier（自动修）；只检查用 pnpm lint:check
pnpm lint:style       # Stylelint（自动修）；只检查用 pnpm lint:style:check
pnpm ui:check         # 两套组件库的隔离检查
pnpm i18n:check       # 两种语言包的键必须一致
pnpm test             # Vitest 单元测试
pnpm build            # ui:check → i18n:check → vue-tsc → vite build，产物在 dist/
```

PC 与平板（≥ 768）用 Element Plus，手机（< 768）用 Vant，按窗口宽度选视图。两套组件库都按需引入，不做全量注册。

## 目录

```
src/
  api/            接口层（http.ts 是 axios 工厂；portal.ts 门户；admin/ 后台各模块）
  types/          全部类型（index.ts 实体与接口；router.d.ts 路由 meta；components.d.ts 组件类型）
  i18n/           vue-i18n 实例；locales/<语言>/<命名空间>.json；errors.ts 错误码 → 文案
  styles/         theme.scss 主题变量、global.scss 全局样式、_breakpoints.scss 断点、_mixins.scss
  ui/             feedback.ts（toast / confirm）、elementLocale.ts —— 与组件库打交道的唯一公共出口
  composables/    useResponsive、useListPage、usePermission、useLocaleFormat、useViewProps
  utils/          time、authCode、dict、download、clipboard、dom、menu、appTree
  stores/         platform（平台公开信息，两端共用）
  router/         index.ts（实例、语言初始化、守卫）、routes.ts（路由表）
  components/     common/（不依赖组件库）、pc/（Element Plus）、mobile/（Vant）
  portal/         门户模块：layouts、views（verify、portal）、components、composables、stores
  admin/          后台模块：layouts、stores（user、app）、components、views（login、dashboard、error、各业务页面）
tests/ scripts/  单元测试；构建前的两个检查脚本
```

## 写一个后台页面

每个页面一个目录 `src/admin/views/<模块>/<页面>/`，四个文件：

- `use<Page>.ts`：全部逻辑（筛选、分页、请求、弹层开关），返回一个状态对象；不引用任何组件库，弹提示走 `@/ui/feedback`。
- `index.vue`：`const state = use<Page>()`，`<component :is="isMobile ? MobileView : PcView" v-bind="state" />`（两份视图用 `defineAsyncComponent`）。
- `Pc.vue` / `Mobile.vue`：`const props = defineProps<XxxState>(); const state = useViewProps(props)`，模板里读写 `state.xxx`；
  Pc 只用 Element Plus，Mobile 只用 Vant。列表页直接套 `ListPage` / `CardList`，数据用 `useListPage`。
- 路由已经在 `src/router/routes.ts` 里声明好了（meta.key、permission、group、order），页面键与接口下发的 `menus` 对应。
  工作台的快捷操作会用 `?create=1`、`?check=1`、`?status=unhealthy` 这类查询参数打开对应页面，页面可据此自动打开弹层或带上筛选。

## 约定

- 排版只用 CSS Grid，不写 flex；类名用 BEM。Stylelint 会检查。
- 界面文案全部走语言包，模板与脚本里不直接写中文；枚举值的文案用 `utils/dict.ts`。
- 新增命名空间：在 `src/i18n/locales/zh-CN/` 与 `en-US/` 各加一个同名的 json，顶层键等于文件名，不用改代码。
  新增错误码：在 `i18n/errors.ts` 的 `ERROR_KEYS` 登记，并在两份 `errors.json` 里各加一条。
- 时间是北京时间字符串，原样显示，不要用 `new Date(string)` 解析。
- 手机端：高度用 100dvh，输入框字号不小于 16px，触控目标不小于 40px（主要操作 44px），贴底元素留安全区，
  悬停样式写在 `@media (hover: hover)` 里，弹层渲染在页面里、不传送到 body。
