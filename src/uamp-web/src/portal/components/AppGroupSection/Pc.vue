<!-- 应用分组区块（PC 与平板）：分组标题 + 一行三个应用卡片（平板与小窗口一行两个）。只出现有可访问应用的分组。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import AppCard from '@/portal/components/AppCard/Pc.vue'
import {firstChar, groupTone, isImageSource} from '@/portal/components/AppCard/AppCard'
import type {PortalMenuGroup} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<{group: PortalMenuGroup; index: number}>()
const {t, n} = useI18n()

const tone = computed(() => `tone--${groupTone(props.index)}`)
const icon = computed(() => (isImageSource(props.group.icon) ? props.group.icon : ''))
</script>

<template>
  <section class="app-group" :class="tone" :aria-label="group.name">
    <h3 class="app-group__head">
      <span class="app-group__ico">
        <img v-if="icon" :src="icon" alt="" />
        <template v-else>{{ firstChar(group.name) }}</template>
      </span>
      <span class="app-group__name">{{ group.name }}</span>
      <span class="app-group__count">{{ t('common.count.apps', {n: n(group.apps.length)}) }}</span>
    </h3>
    <div class="app-group__grid">
      <AppCard v-for="app in group.apps" :key="app.code" :app="app" />
    </div>
  </section>
</template>

<style scoped lang="scss">
@use '../../../styles/breakpoints' as *;

.app-group {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  gap: 10px;
}

.app-group__head {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 8px;
  margin: 0;
  padding-right: 14px;
  font-size: 15px;
  font-weight: 700;
}

.app-group__ico {
  display: inline-grid;
  place-content: center;
  width: 30px;
  height: 30px;
  overflow: hidden;
  border-radius: 9px;
  font-size: 15px;
  font-weight: 700;
  color: var(--u-tone-text);
  background: var(--u-tone-soft);

  img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
}

.app-group__count {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--u-text-3);
}

// 应用卡片：一行三个等分
.app-group__grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  justify-self: stretch;

  @include tablet-down {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
