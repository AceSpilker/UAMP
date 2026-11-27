<!-- 404 页面不存在（手机）：状态码、标题、一句说明 + 按钮。主按钮"回到工作台"在上（原型图 16）。顶栏的返回箭头由后台外壳控制，页面文件改不到（见报告）。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import type {NotFoundPageState} from './use404'

defineOptions({inheritAttrs: false})
const props = defineProps<NotFoundPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <div class="m-err">
    <span class="m-err__code">404</span>
    <h2 class="m-err__title">{{ t('error.notFound.title') }}</h2>
    <p class="m-err__sub">{{ t('error.notFound.subMobile') }}</p>
    <div class="m-err__acts">
      <van-button block type="primary" @click="state.home()">{{
        t('error.backToDashboard')
      }}</van-button>
      <van-button block plain type="primary" @click="state.back()">{{
        t('error.back')
      }}</van-button>
    </div>
  </div>
</template>

<style scoped lang="scss">
.m-err {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  place-content: center;
  justify-items: center;
  gap: 6px;
  width: 100%;
  max-width: 320px;
  min-height: 100%;
  margin: 0 auto;
  padding: 24px 12px calc(24px + env(safe-area-inset-bottom));
  text-align: center;
}

.m-err__code {
  font-size: 64px;
  font-weight: 800;
  line-height: 1.1;
  letter-spacing: -2px;
  background: linear-gradient(135deg, #5b6cff, #ec4899);
  background-clip: text;
  color: transparent;
}

.m-err__title {
  margin: 4px 0 0;
  font-size: 18px;
  font-weight: 800;
}

.m-err__sub {
  margin: 0;
  padding: 0 4px;
  font-size: 13.5px;
  line-height: 1.7;
  color: var(--u-text-2);
}

.m-err__acts {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  width: 100%;
  max-width: 260px;
  margin-top: 18px;

  :deep(.van-button) {
    height: 44px;
  }
}
</style>
