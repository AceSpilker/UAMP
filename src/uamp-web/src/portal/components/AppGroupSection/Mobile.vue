<!-- 应用分组区块（手机）：分组标题 + 一行两个应用卡片 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import AppCard from '@/portal/components/AppCard/Mobile.vue'
import {firstChar, groupTone, isImageSource} from '@/portal/components/AppCard/AppCard'
import type {PortalMenuGroup} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<{group: PortalMenuGroup; index: number}>()
const {n} = useI18n()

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
      <span class="app-group__count">{{ n(group.apps.length) }}</span>
    </h3>
    <div class="app-group__grid">
      <AppCard v-for="app in group.apps" :key="app.code" :app="app" />
    </div>
  </section>
</template>

<style scoped lang="scss">
.app-group {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: stretch;
  gap: 8px;
}

.app-group__head {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr) max-content;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 14px;
  font-weight: 700;
}

.app-group__ico {
  display: inline-grid;
  place-content: center;
  width: 28px;
  height: 28px;
  overflow: hidden;
  border-radius: 9px;
  font-size: 14px;
  color: var(--u-tone-text);
  background: var(--u-tone-soft);

  img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
}

.app-group__name {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.app-group__count {
  font-size: 12px;
  font-weight: 500;
  color: var(--u-text-3);
}

.app-group__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
</style>
