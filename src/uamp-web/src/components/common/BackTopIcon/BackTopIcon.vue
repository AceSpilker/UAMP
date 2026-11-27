<!-- 回到顶部按钮里的图标，两端共用：箭头从一条短底线上方升起 -->
<template>
  <svg class="back-top-icon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
    <path d="M12 16.4V5.6" />
    <path d="M7.2 10.2 12 5.4l4.8 4.8" />
    <path class="back-top-icon__base" d="M7 19.6h10" />
  </svg>
</template>

<style scoped lang="scss">
.back-top-icon {
  display: block;
  fill: none;
  stroke: currentcolor;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;

  &__base {
    opacity: 0.6; // 底线是陪衬，淡一点
  }
}
</style>
