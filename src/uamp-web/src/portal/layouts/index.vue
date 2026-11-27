<!-- 门户外壳：选端。手机渲染 MobileLayout（Vant），其余渲染 PortalLayout（Element Plus）。
     两份外壳都是异步组件，用到哪份才下载哪份。 -->
<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
import {useResponsive} from '@/composables/useResponsive'

const PortalLayout = defineAsyncComponent(() => import('./PortalLayout.vue'))
const MobileLayout = defineAsyncComponent(() => import('./MobileLayout.vue'))
const {isMobile} = useResponsive()
</script>

<template>
  <component :is="isMobile ? MobileLayout : PortalLayout">
    <RouterView />
  </component>
</template>
