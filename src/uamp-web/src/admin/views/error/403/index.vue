<!-- 403 错误页：选端。手机渲染 Mobile.vue，其余渲染 Pc.vue -->
<script setup lang="ts">
import {defineAsyncComponent} from 'vue'
import {useResponsive} from '@/composables/useResponsive'
import {useForbidden} from './use403'

const PcView = defineAsyncComponent(() => import('./Pc.vue'))
const MobileView = defineAsyncComponent(() => import('./Mobile.vue'))
const {isMobile} = useResponsive()
const state = useForbidden()
</script>

<template>
  <component :is="isMobile ? MobileView : PcView" v-bind="state" />
</template>
