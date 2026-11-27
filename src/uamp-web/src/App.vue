<script setup lang="ts">
// 根组件只负责渲染路由出口；布局由各路由自己选
import {RouterView} from 'vue-router'
</script>

<template>
  <RouterView />
</template>
