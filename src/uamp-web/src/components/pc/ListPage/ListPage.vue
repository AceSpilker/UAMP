<!-- PC 与平板的列表页骨架：检索区、工具栏、表头、分页都不动，只有表体滚动。
     页面高度撑满内容区（height: 100%），内容区就不出现滚动条，滚动全部发生在表体里。 -->
<script setup lang="ts">
import {computed, useId} from 'vue'
import {useI18n} from 'vue-i18n'
import BackTopIcon from '@/components/common/BackTopIcon/BackTopIcon.vue'
import {pressAsClick} from '@/utils/dom'

defineProps<{
  /** 表格数据（当前页） */
  rows: {id: number}[]
  total: number
  loading: boolean
  page: number
  pageSize: number
  /** 行内操作列的宽度（像素），默认 120 */
  actionWidth?: number
  /** 最近一次失败的提示文案；有值时表格换成失败提示与重试按钮 */
  error?: string | null
}>()
const emit = defineEmits<{
  'update:page': [value: number]
  'update:pageSize': [value: number]
  search: [] // 每页条数变了：回到第一页重新查询
  retry: [] // 点了重试
}>()
const {t} = useI18n()

// el-backtop 的 target 是选择器，内部用 document.querySelector 找元素，所以必须全页唯一
const tableId = useId()
const scrollTarget = computed(() => `#${tableId} .el-scrollbar__wrap`)

function onSizeChange(size: number) {
  emit('update:pageSize', size)
  emit('search')
}
</script>

<template>
  <div class="list-page">
    <el-form v-if="$slots.search" class="list-page__search" @submit.prevent>
      <slot name="search" />
    </el-form>

    <div class="list-page__card">
      <div class="list-page__toolbar">
        <slot name="toolbar" />
      </div>

      <!-- 请求失败：提示 + 重试，不显示表格 -->
      <div v-if="error" class="list-page__error">
        <p class="list-page__error-text">{{ error }}</p>
        <el-button type="primary" @click="emit('retry')">{{ t('common.retry') }}</el-button>
      </div>

      <div v-else :id="tableId" class="list-page__table">
        <!-- height="100%"：表格撑满这一格，表体在表格内部滚动，表头不动。
             show-overflow-tooltip：所有文本列默认单行截断（全局 CSS 也强制 nowrap）+
             悬浮看全文；selection 列自动豁免。确需换行的列由页面自己关掉。 -->
        <el-table
          v-loading="loading"
          :data="rows"
          height="100%"
          row-key="id"
          show-overflow-tooltip
          :empty-text="t('common.noData')"
        >
          <slot />
          <el-table-column
            v-if="$slots.actions"
            :label="t('common.actions')"
            :width="actionWidth ?? 120"
            fixed="right"
            :show-overflow-tooltip="false"
          >
            <template #default="{row}"><slot name="actions" :row="row" /></template>
          </el-table-column>
        </el-table>
      </div>

      <div class="list-page__pager">
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next, jumper"
          background
          @current-change="emit('update:page', $event)"
          @size-change="onSizeChange"
        />
      </div>
    </div>

    <!-- 回到顶部：挂在卡片这一层（不在滚动容器里），跟随表体的滚动，滚动超过 120px 才出现 -->
    <el-backtop
      :target="scrollTarget"
      :visibility-height="120"
      :right="22"
      :bottom="76"
      :aria-label="t('common.backToTop')"
      role="button"
      tabindex="0"
      @keydown.enter.space.prevent="pressAsClick"
    >
      <BackTopIcon />
    </el-backtop>
  </div>
</template>

<style scoped lang="scss">
@use '../../../styles/back-top' as *;

.list-page {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr); // 检索区 + 列表卡片；卡片占满剩余高度
  gap: 12px;
  height: 100%; // 撑满内容区：页面本身不滚动
  min-height: 0;

  &__search {
    display: grid;
    grid-template-columns: repeat(
      auto-fill,
      minmax(190px, 1fr)
    ); // 每列不小于 190px，字段多时自动换行

    gap: 12px;
    padding: 14px 16px;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 86%);

    :deep(.el-form-item) {
      min-width: 0;
      margin: 0;
    }

    :deep(.el-date-editor) {
      width: 100%; // 日期范围选择器默认定宽，这里撑满格子
    }

    :deep(.el-input),
    :deep(.el-select) {
      width: 100%;
    }

    :deep(.span-2) {
      grid-column: span 2; // 关键字、时间范围这类需要更宽的检索项占两格
    }
  }

  &__card {
    position: relative; // 回到顶部按钮（绝对定位）的参照
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto; // 工具栏 + 表格 + 分页；表格占满剩余高度
    min-width: 0;
    min-height: 0;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 86%);
  }

  &__toolbar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
  }

  &__table {
    min-width: 0;
    min-height: 0;
  }

  &__error {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: center;
    align-content: center;
    gap: 12px;
    min-height: 0;
    color: var(--u-text-2);
  }

  &__error-text {
    margin: 0;
    font-size: 14px;
  }

  &__pager {
    display: grid;
    justify-content: end;
    padding: 10px 16px;
    border-top: 1px solid #eef0f8;
  }

  :deep(.el-backtop) {
    @include back-top; // 两端同一种按钮（见"回到顶部"）；绝对定位，相对列表卡片

    --el-backtop-bg-color: transparent; // Element Plus 默认的底色与悬停底色不要，只留渐变
    --el-backtop-hover-bg-color: transparent;
  }
}
</style>
