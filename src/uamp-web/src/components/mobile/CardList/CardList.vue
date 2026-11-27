<!-- 手机的列表页骨架：检索区固定在顶栏下面，卡片列表滚动（下拉刷新、上拉加载），右下角是回到顶部 -->
<script setup lang="ts">
import {useTemplateRef} from 'vue'
import {useI18n} from 'vue-i18n'
import BackTopIcon from '@/components/common/BackTopIcon/BackTopIcon.vue'
import {pressAsClick} from '@/utils/dom'

const loading = defineModel<boolean>('loading', {default: false}) // 正在加载下一页（van-list 触发 load 前会把它置为 true）。van-list 的 v-model 是 v-model:loading，不是 modelValue
const refreshing = defineModel<boolean>('refreshing', {default: false}) // 正在下拉刷新
withDefaults(
  defineProps<{
    finished: boolean // 已是最后一页
    empty: boolean // 当前筛选条件下没有数据
    /** 最近一次失败的提示文案；有值时列表底部显示它，点一下重试 */
    error?: string | null
    /** 空状态的说明文字 */
    emptyText?: string
  }>(),
  {error: null, emptyText: ''},
)
const emit = defineEmits<{
  refresh: []
  load: []
}>()

const {t} = useI18n()
const scrollEl = useTemplateRef<HTMLElement>('scrollEl')
</script>

<template>
  <div class="card-list">
    <!-- 检索区：不在滚动容器里，固定在顶栏下面 -->
    <div v-if="$slots.search" class="card-list__search">
      <slot name="search" />
    </div>

    <!-- 外层只负责定位，内层负责滚动：回到顶部按钮挂在外层，不会跟着列表滚走 -->
    <div class="card-list__body">
      <div ref="scrollEl" class="card-list__scroll">
        <van-pull-refresh
          v-model="refreshing"
          :success-text="t('common.success')"
          @refresh="emit('refresh')"
        >
          <van-list
            v-model:loading="loading"
            :finished="finished"
            :error="!!error"
            :error-text="error ?? ''"
            :finished-text="t('common.noMore')"
            :loading-text="t('common.loading')"
            :immediate-check="false"
            @load="emit('load')"
          >
            <slot />
          </van-list>
          <van-empty
            v-if="empty && !loading && !error"
            :description="emptyText || t('common.noData')"
          />
        </van-pull-refresh>
      </div>
      <!-- :teleport="null"：按钮就渲染在这里（默认会传送到 body、固定在浏览器窗口右下角） -->
      <van-back-top
        :target="scrollEl"
        :teleport="null"
        :offset="200"
        :right="14"
        :bottom="16"
        :aria-label="t('common.backToTop')"
        role="button"
        tabindex="0"
        @keydown.enter.space.prevent="pressAsClick"
      >
        <BackTopIcon />
      </van-back-top>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use '../../../styles/back-top' as *;

.card-list {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr); // 检索区 + 列表区，整体撑满内容区
  height: 100%;
  min-height: 0;

  &__search {
    position: relative;
    z-index: 2;
    border-bottom: 1px solid #eef0f8;
    background: #fff;
  }

  &__body {
    position: relative; // 回到顶部按钮（绝对定位）的参照
    display: grid;
    grid-template-rows: minmax(0, 1fr);
    min-height: 0;
  }

  &__scroll {
    min-height: 0;
    padding: 0 16px calc(16px + env(safe-area-inset-bottom)); // 卡片离屏幕左右各 16px
    overflow: auto;
    overscroll-behavior: contain; // 滚到头时不带动后面的页面
  }

  :deep(.van-back-top) {
    @include back-top; // 两端同一种按钮（见"回到顶部"）；绝对定位，相对列表区
  }
}
</style>
