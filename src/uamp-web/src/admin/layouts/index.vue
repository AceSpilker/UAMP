<!-- 后台外壳：选端。手机渲染 MobileLayout（Vant），其余渲染 AdminLayout（Element Plus）。
     两份外壳都是异步组件，用到哪份才下载哪份。外壳互换时里面的页面会重新挂载。 -->
<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
import {useResponsive} from '@/composables/useResponsive'

const AdminLayout = defineAsyncComponent(() => import('./AdminLayout.vue'))
const MobileLayout = defineAsyncComponent(() => import('./MobileLayout.vue'))
const {isMobile} = useResponsive()
</script>

<template>
  <component :is="isMobile ? MobileLayout : AdminLayout">
    <RouterView />
  </component>
</template>
