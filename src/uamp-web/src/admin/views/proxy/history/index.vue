<!-- 配置历史版本：选端。手机渲染 Mobile.vue，其余渲染 Pc.vue；状态由 useHistoryPage 持有 -->
<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
import {useResponsive} from '@/composables/useResponsive'
import {useHistoryPage} from './useHistoryPage'

const PcView = defineAsyncComponent(() => import('./Pc.vue'))
const MobileView = defineAsyncComponent(() => import('./Mobile.vue'))
const {isMobile} = useResponsive()
const state = useHistoryPage()
</script>

<template>
  <component :is="isMobile ? MobileView : PcView" v-bind="state" />
</template>
