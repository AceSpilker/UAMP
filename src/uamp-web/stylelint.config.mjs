// file: uamp-web/stylelint.config.mjs
export default {
  extends: ['stylelint-config-standard-scss'],
  rules: {
    // 布局只用 CSS Grid：不写 flex 属性，display 也不取 flex / inline-flex
    'property-disallowed-list': ['/^flex/'],
    'declaration-property-value-disallowed-list': {display: ['flex', 'inline-flex', '/flex$/']},

    // 类名用 BEM：block、block__element、block--modifier
    'selector-class-pattern': [
      '^[a-z][a-z0-9]*(?:-[a-z0-9]+)*(?:__[a-z0-9]+(?:-[a-z0-9]+)*)?(?:--[a-z0-9]+(?:-[a-z0-9]+)*)?$',
      {message: '类名用 BEM 写法：block、block__element、block--modifier'},
    ],

    // Vue 的 :deep() 是 scoped 样式穿透用的伪类，Stylelint 不认识，要显式豁免
    'selector-pseudo-class-no-unknown': [
      true,
      {ignorePseudoClasses: ['deep', 'global', 'slotted']},
    ],

    // 页面骨架的 areas / columns / rows 分开写，不合并成 grid-template 简写
    'declaration-block-no-redundant-longhand-properties': [
      true,
      {ignoreShorthands: ['grid-template']},
    ],
  },
  overrides: [{files: ['**/*.vue'], customSyntax: 'postcss-html'}], // .vue 文件只检查 <style> 块
}
