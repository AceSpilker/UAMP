<!-- 应用图标（接口返回的 base64 图片 / 首字母兜底），两端共用：门户卡片、应用列表、菜单编辑、健康检查都显示这一份 -->
<script setup lang="ts">
import {computed} from 'vue'
import type {AppIconSize} from './AppIcon'
import {initialOf, toneOf} from './AppIcon'

const props = withDefaults(
  defineProps<{
    /** base64 图片地址；空 = 显示首字母 */
    icon?: string | null
    name: string
    size?: AppIconSize
    /** 方形圆角大一点（门户卡片用） */
    round?: boolean
  }>(),
  {icon: '', size: 'md', round: false},
)

const tone = computed(() => `tone--${toneOf(props.name)}`)
</script>

<template>
  <span
    class="app-icon"
    :class="[`app-icon--${size}`, tone, {'app-icon--letter': !icon, 'app-icon--round': round}]"
    aria-hidden="true"
  >
    <img v-if="icon" :src="icon" alt="" />
    <template v-else>{{ initialOf(name) }}</template>
  </span>
</template>

<style scoped lang="scss">
.app-icon {
  display: inline-grid;
  place-content: center;
  width: 38px;
  height: 38px;
  overflow: hidden;
  border-radius: 11px;
  color: var(--u-tone-text);
  font-size: 19px;
  font-weight: 700;
  background: var(--u-tone-soft);

  &--xs {
    width: 22px;
    height: 22px;
    border-radius: 7px;
    font-size: 12px;
  }

  &--sm {
    width: 30px;
    height: 30px;
    border-radius: 9px;
    font-size: 16px;
  }

  &--lg {
    width: 50px;
    height: 50px;
    border-radius: 14px;
    font-size: 24px;
  }

  &--xl {
    width: 64px;
    height: 64px;
    border-radius: 18px;
    font-size: 30px;
  }

  &--round {
    border-radius: 18px;
  }

  &--letter {
    color: #fff;
    background: linear-gradient(135deg, var(--u-tone-2), var(--u-tone));
    box-shadow:
      0 8px 16px -8px var(--u-tone-glow),
      inset 0 1px 0 rgb(255 255 255 / 35%);
  }

  img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
}
</style>
