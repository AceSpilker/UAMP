<!-- 应用门户首页：选端。手机渲染 Mobile.vue，其余渲染 Pc.vue；状态由 usePortal 持有 -->
<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
import {useResponsive} from '@/composables/useResponsive'
import {usePortal} from './usePortal'

const PcView = defineAsyncComponent(() => import('./Pc.vue'))
const MobileView = defineAsyncComponent(() => import('./Mobile.vue'))
const {isMobile} = useResponsive()
const state = usePortal()
</script>

<template>
  <component :is="isMobile ? MobileView : PcView" v-bind="state" />
</template>
