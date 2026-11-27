<!-- 应用门户首页（PC 与平板，Element Plus）：欢迎卡（搜索是手机形态，PC 不放）+ 按分组的应用卡片 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import AppGroupSection from '@/portal/components/AppGroupSection/Pc.vue'
import type {PortalPageState} from './usePortal'

defineOptions({inheritAttrs: false})
const props = defineProps<PortalPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <div class="portal-page">
    <el-alert
      v-if="state.forbidden"
      class="portal-page__forbidden"
      type="warning"
      show-icon
      :closable="false"
      :title="t('portal.forbidden')"
      role="alert"
    />

    <section class="portal-page__hero">
      <h2 class="portal-page__hello">{{ t('portal.home.hello', {name: state.name}) }}</h2>
      <p class="portal-page__sub">
        {{ t('portal.home.helloSub', {apps: state.appCount, duration: state.durationText}) }}
      </p>
      <span class="portal-page__shield">
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <path
            d="M8 1.6 13 3.5v4.1c0 3.2-2.1 5.4-5 6.8-2.9-1.4-5-3.6-5-6.8V3.5Z"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linejoin="round"
          />
          <path
            d="m5.8 7.9 1.6 1.6 3-3.2"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
        <span>{{ t('portal.home.onlyAuthorized') }}</span>
      </span>
    </section>

    <el-skeleton v-if="state.menuLoading" class="portal-page__card" :rows="6" animated />
    <el-result
      v-else-if="state.menuError"
      class="portal-page__card"
      icon="warning"
      :title="t('common.loadFailed')"
      :sub-title="state.menuError"
    >
      <template #extra>
        <el-button type="primary" @click="state.reloadMenu()">{{ t('common.retry') }}</el-button>
      </template>
    </el-result>
    <el-empty
      v-else-if="state.isEmpty"
      class="portal-page__card"
      :description="t('portal.home.noApps')"
      :image-size="120"
    />
    <el-empty
      v-else-if="state.noMatch"
      class="portal-page__card"
      :description="t('portal.home.noMatch')"
      :image-size="120"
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
  gap: 16px;
  min-width: 0;
}

.portal-page__forbidden {
  border-radius: 12px;
}

.portal-page__hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  gap: 6px;
  padding: 20px 24px;
  border: 1px solid rgb(255 255 255 / 95%);
  border-radius: 18px;
  background: linear-gradient(120deg, #e8ebff 0%, #f3e7ff 52%, #ffe7f1 100%);
  box-shadow: 0 20px 44px -30px rgb(107 92 255 / 70%);
}

.portal-page__hello {
  margin: 0;
  font-size: 22px;
  font-weight: 800;
}

.portal-page__sub {
  margin: 0;
  font-size: 14px;
  color: #4b5168;
}

.portal-page__shield {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 6px;
  margin-top: 6px;
  padding: 5px 12px;
  border: 1px solid #c7d2fe;
  border-radius: 99px;
  font-size: 12.5px;
  font-weight: 650;
  color: var(--u-primary);
  background: rgb(255 255 255 / 80%);

  svg {
    display: block;
  }
}

.portal-page__card {
  border-radius: 16px;
  background: rgb(255 255 255 / 86%);
}
</style>
