<!-- 应用卡片（PC 与平板）：图标、名称、一句话描述；整卡可点，在新标签页打开应用（用户指定）。 -->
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
    <AppIcon :icon="app.icon" :name="app.name" size="lg" />
    <span class="app-card__name">{{ app.name }}</span>
    <span class="app-card__desc">{{ app.description }}</span>
    <span class="app-card__foot">
      <span class="app-card__path">{{ app.url }}</span>
      <span class="app-card__go">
        {{ t('portal.home.openApp') }}
        <svg class="app-card__arrow" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <path
            d="M3 8h9M8.6 4.4 12.2 8l-3.6 3.6"
            fill="none"
            stroke="currentColor"
            stroke-width="1.7"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </span>
    </span>
  </a>
</template>

<style scoped lang="scss">
.app-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  justify-items: start;
  gap: 4px;
  min-width: 0;
  padding: 16px;
  border: 1px solid #e7e9f6;
  border-radius: 16px;
  color: inherit;
  text-decoration: none;
  background: rgb(255 255 255 / 95%);
  box-shadow: 0 12px 28px -20px rgb(31 36 55 / 40%);
  cursor: pointer;
  transition:
    transform 0.18s,
    box-shadow 0.18s,
    border-color 0.18s;

  &:focus-visible {
    outline: 2px solid var(--u-primary);
    outline-offset: 2px;
  }
}

.app-card__name {
  max-width: 100%;
  margin-top: 2px;
  overflow: hidden;
  font-size: 15.5px;
  font-weight: 700;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.app-card__desc {
  max-width: 100%;
  overflow: hidden;
  font-size: 13px;
  line-height: 1.6;
  color: var(--u-text-3);
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.app-card__foot {
  display: grid;
  grid-template-columns: minmax(0, max-content) max-content;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  margin-top: 12px;
}

// 访问路径：等宽小 chip（如 /data）
.app-card__path {
  overflow: hidden;
  padding: 2px 8px;
  border-radius: 7px;
  font-family: var(--u-font-mono);
  font-size: 12px;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: var(--u-tone);
  background: var(--u-tone-soft);
}

.app-card__go {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 2px;
  font-size: 13px;
  font-weight: 650;
  color: var(--u-tone);
}

@media (hover: hover) {
  .app-card:hover {
    border-color: var(--u-tone);
    box-shadow: 0 20px 36px -22px var(--u-tone-glow);
    transform: translateY(-3px);
  }
}
</style>
