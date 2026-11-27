<!-- 授权验证页（手机，Vant）：上下排列的标题与表单，下方是两行的备案页脚 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import AuthShell from '@/components/mobile/AuthShell/AuthShell.vue'
import VerifyForm from '@/portal/components/VerifyForm/Mobile.vue'
import type {VerifyPageState} from './useVerify'

defineOptions({inheritAttrs: false})
const props = defineProps<VerifyPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <AuthShell :brand-sub="t('brand.portal')" restricted>
    <div v-if="state.notice" class="verify-page__notice" role="alert">
      <van-icon name="warning-o" class="verify-page__notice-icon" aria-hidden="true" />
      <span>{{ state.notice }}</span>
    </div>
    <VerifyForm v-bind="props" />
  </AuthShell>
</template>

<style scoped lang="scss">
.verify-page__notice {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: start;
  gap: 6px;
  padding: 9px 12px;
  border-radius: 12px;
  font-size: 13px;
  line-height: 1.5;
  color: #b45309;
  background: #fffbeb;
}

.verify-page__notice-icon {
  margin-top: 2px;
  font-size: 16px;
}
</style>
