<!-- 代理规则管理：选端。手机渲染 Mobile.vue，其余渲染 Pc.vue；状态由 useRulePage 持有 -->
<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
import {useResponsive} from '@/composables/useResponsive'
import {useRulePage} from './useRulePage'

const PcView = defineAsyncComponent(() => import('./Pc.vue'))
const MobileView = defineAsyncComponent(() => import('./Mobile.vue'))
const {isMobile} = useResponsive()
const state = useRulePage()
</script>

<template>
  <component :is="isMobile ? MobileView : PcView" v-bind="state" />
</template>
