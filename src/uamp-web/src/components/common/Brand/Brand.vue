<!-- 平台品牌：Logo（系统参数里的图片，没有则显示首字母方块）+ 名称。
     用在后台侧边导航顶部与手机导航弹层里。只引用项目变量，不依赖任何一套组件库。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {usePlatformStore} from '@/stores/platform'

/**
 * sub：名称下面的一行小字（如"管理后台"）；不传时显示全称里第一个词以外的部分
 * compact：只显示 Logo（平板与小窗口的导航收成一列图标时）
 */
const props = defineProps<{
  sub?: string | null
  compact?: boolean
}>()

const platform = usePlatformStore()
const rest = computed(() => platform.displayName.split(/\s+/).slice(1).join(' '))
const caption = computed(() => props.sub ?? rest.value)
</script>

<template>
  <div class="brand" :class="{'brand--compact': compact}">
    <span class="brand__logo" :class="{'brand__logo--image': platform.logo}">
      <img v-if="platform.logo" :src="platform.logo" alt="" />
      <template v-else>{{ platform.initial }}</template>
    </span>
    <span v-if="!compact" class="brand__text">
      <b class="brand__name">{{ platform.shortName }}</b>
      <i v-if="caption" class="brand__sub">{{ caption }}</i>
    </span>
  </div>
</template>

<style scoped lang="scss">
.brand {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  padding: 4px 6px 16px;
  min-width: 0;

  &--compact {
    grid-template-columns: minmax(0, 1fr);
    justify-items: center;
    padding-right: 0;
    padding-left: 0;
  }
}

.brand__logo {
  display: inline-grid;
  place-content: center;
  width: 34px;
  height: 34px;
  overflow: hidden;
  border-radius: 10px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6 55%, #ec4899);
  color: #fff;
  font-size: 17px;
  font-weight: 800;
  box-shadow: 0 8px 18px -8px rgb(139 92 246 / 90%);

  &--image {
    background: var(--u-bg-container);
    box-shadow: none;
  }

  img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
}

.brand__text {
  display: grid;
  min-width: 0;
}

.brand__name {
  overflow: hidden;
  font-size: 16px;
  line-height: 1.2;
  letter-spacing: 0.5px;
  white-space: nowrap;
  text-overflow: ellipsis;
  background: linear-gradient(90deg, #4338ca, #7e22ce);
  background-clip: text;
  color: transparent;
}

.brand__sub {
  overflow: hidden;
  font-size: 11px;
  font-style: normal;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
