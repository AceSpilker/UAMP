<!-- 门户的空白布局：验证页。没有顶栏，页面自己的 Pc / Mobile 视图负责整页的样子（品牌区 + 表单 + 备案页脚） -->
<template>
  <div class="blank-layout">
    <RouterView />
  </div>
</template>

<style scoped lang="scss">
.blank-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-height: 100dvh;
}
</style>
