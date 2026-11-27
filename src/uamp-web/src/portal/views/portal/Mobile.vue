<!-- 应用门户首页（手机，Vant）：欢迎卡 + 按分组的应用卡片（一行两个）。搜索栏固定在外壳的导航栏下面，不在页面里 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import AppGroupSection from '@/portal/components/AppGroupSection/Mobile.vue'
import type {PortalPageState} from './usePortal'

defineOptions({inheritAttrs: false})
const props = defineProps<PortalPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <div class="portal-page">
    <div v-if="state.forbidden" class="portal-page__forbidden" role="alert">
      <van-icon name="warning-o" class="portal-page__forbidden-icon" aria-hidden="true" />
      <span>{{ t('portal.forbidden') }}</span>
    </div>

    <section class="portal-page__hello">
      <b>{{ t('portal.home.hello', {name: state.name}) }}</b>
      <i>{{ t('portal.home.helloSub', {apps: state.appCount, duration: state.durationText}) }}</i>
      <span
        class="portal-page__remaining"
        :class="{'portal-page__remaining--warn': state.expiringSoon}"
      >
        <van-icon name="clock-o" aria-hidden="true" />
        <span>{{ t('portal.session.remainingShort', {time: state.remainingText}) }}</span>
      </span>
    </section>

    <van-skeleton v-if="state.menuLoading" :row="6" class="portal-page__card" />
    <div v-else-if="state.menuError" class="portal-page__state portal-page__card" role="alert">
      <p class="portal-page__state-text">{{ state.menuError }}</p>
      <van-button type="primary" size="small" @click="state.reloadMenu()">{{
        t('common.retry')
      }}</van-button>
    </div>
    <van-empty
      v-else-if="state.isEmpty"
      class="portal-page__card"
      :description="t('portal.home.noApps')"
    />
    <van-empty
      v-else-if="state.noMatch"
      class="portal-page__card"
      :description="t('portal.home.noMatch')"
    />
    <template v-else>
      <AppGroupSection
        v-for="(group, index) in state.groups"
        :key="group.code"
        :group="group"
        :index="index"
      />
    </template>
  </div>
</template>

<style scoped lang="scss">
.portal-page {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;
  padding: 12px 0 calc(16px + env(safe-area-inset-bottom));
  min-width: 0;
}

.portal-page__forbidden {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: start;
  gap: 6px;
  padding: 9px 12px;
  border: 1px solid #fde68a;
  border-radius: 12px;
  font-size: 13px;
  line-height: 1.5;
  color: #b45309;
  background: #fffbeb;
}

.portal-page__forbidden-icon {
  margin-top: 2px;
  font-size: 16px;
}

.portal-page__hello {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 4px;
  padding: 14px 16px;
  border: 1px solid #e7e9f6;
  border-radius: 16px;
  background: linear-gradient(135deg, rgb(238 240 255 / 92%), rgb(253 234 244 / 92%));

  b {
    overflow: hidden;
    font-size: 17px;
    font-weight: 800;
    text-overflow: ellipsis;
  }

  i {
    font-size: 12.5px;
    font-style: normal;
    line-height: 1.55;
    color: var(--u-text-2);
  }
}

.portal-page__remaining {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 5px;
  margin-top: 4px;
  padding: 4px 10px;
  border: 1px solid #fbd38d;
  border-radius: 99px;
  font-size: 12.5px;
  font-weight: 650;
  color: #b45309;
  background: linear-gradient(135deg, #fff8e1, #ffe9b8);

  &--warn {
    border-color: #fcb9c4;
    color: #be123c;
    background: #ffe4e8;
  }
}

.portal-page__card {
  padding: 12px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 90%);
}

.portal-page__state {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: center;
  gap: 10px;
}

.portal-page__state-text {
  margin: 0;
  font-size: 13.5px;
  text-align: center;
  color: var(--u-text-2);
}
</style>
