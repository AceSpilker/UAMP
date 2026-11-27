<!-- 后台的空白布局：登录页。没有侧边导航与顶栏；页面自己的 Pc / Mobile 视图负责整页的样子 -->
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
