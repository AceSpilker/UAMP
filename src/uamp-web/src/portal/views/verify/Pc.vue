<!-- 授权验证页（PC 与平板，Element Plus）：左右分栏——品牌区 + 表单；提示条在表单上方 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import AuthShell from '@/components/pc/AuthShell/AuthShell.vue'
import VerifyForm from '@/portal/components/VerifyForm/Pc.vue'
import type {VerifyPageState} from './useVerify'

defineOptions({inheritAttrs: false})
const props = defineProps<VerifyPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <AuthShell
    :hero-title="state.heroTitle"
    :hero-sub="state.heroSub"
    :features="state.features"
    :brand-sub="t('brand.portal')"
    restricted
  >
    <el-alert
      v-if="state.notice"
      class="verify-page__notice"
      type="warning"
      show-icon
      :closable="false"
      :title="state.notice"
      role="alert"
    />
    <VerifyForm v-bind="props" />
  </AuthShell>
</template>

<style scoped lang="scss">
.verify-page__notice {
  border-radius: 12px;
}
</style>
