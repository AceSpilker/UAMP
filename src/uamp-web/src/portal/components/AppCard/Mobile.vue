<!-- 应用卡片（手机）：图标、名称、描述（最多两行）；整卡可点，在新标签页打开应用（用户指定）。一行两个。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import {toneOf} from '@/components/common/AppIcon/AppIcon'
import type {PortalApp} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<{app: PortalApp}>()
const {t} = useI18n()

const tone = computed(() => `tone--${toneOf(props.app.code || props.app.name)}`)
</script>

<template>
  <a
    class="app-card"
    :class="tone"
    :href="app.url"
    target="_blank"
    rel="noopener noreferrer"
    :aria-label="t('portal.home.openAppAria', {name: app.name})"
  >
    <AppIcon :icon="app.icon" :name="app.name" size="lg" round />
    <span class="app-card__name">{{ app.name }}</span>
    <span class="app-card__desc">{{ app.description }}</span>
  </a>
</template>

<style scoped lang="scss">
.app-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  justify-items: start;
  gap: 6px;
  min-width: 0;
  min-height: 44px; // 触控目标不小于 44px（实际远高于此）
  padding: 12px;
  border: 1px solid #e7e9f6;
  border-radius: 16px;
  color: inherit;
  text-align: left;
  text-decoration: none;
  background: rgb(255 255 255 / 95%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -26px var(--u-tone-glow);
  cursor: pointer;

  &:focus-visible {
    outline: 2px solid var(--u-primary);
    outline-offset: 2px;
  }
}

.app-card__name {
  max-width: 100%;
  overflow: hidden;
  font-size: 14px;
  font-weight: 700;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.app-card__desc {
  max-width: 100%;
  overflow: hidden;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--u-text-3);
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
</style>
