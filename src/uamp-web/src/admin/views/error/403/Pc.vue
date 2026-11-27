<!-- 403 没有权限（PC 与平板）：状态码、标题、一句说明、"返回上一页"与"回到工作台" -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import type {ForbiddenPageState} from './use403'

defineOptions({inheritAttrs: false})
const props = defineProps<ForbiddenPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <div class="err">
    <div class="err__card" role="alert">
      <span class="err__code">403</span>
      <h2 class="err__title">{{ t('error.forbidden.title') }}</h2>
      <p class="err__sub">{{ t('error.forbidden.sub') }}</p>
      <div class="err__acts">
        <el-button @click="state.back()">{{ t('error.back') }}</el-button>
        <el-button type="primary" @click="state.home()">{{ t('error.backToDashboard') }}</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/mixins' as *;

.err {
  display: grid;
  place-items: center;
  min-height: 100%;
  padding: 24px;
}

.err__card {
  @include card;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: center;
  gap: 8px;
  max-width: 440px;
  padding: 36px 32px 30px;
  text-align: center;
  border-radius: 20px;
}

.err__code {
  font-size: 64px;
  font-weight: 800;
  letter-spacing: -2px;
  line-height: 1.1;
  background: linear-gradient(135deg, #5b6cff, #ec4899);
  background-clip: text;
  color: transparent;
}

.err__title {
  margin: 0;
  font-size: 20px;
  font-weight: 800;
}

.err__sub {
  margin: 0;
  font-size: 14px;
  line-height: 1.7;
  color: var(--u-text-2);
}

.err__acts {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  gap: 10px;
  margin-top: 10px;

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}
</style>
