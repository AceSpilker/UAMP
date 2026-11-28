<!-- 配置发布记录（PC 与平板，Element Plus）：检索区 + 表格 + 分页；详情与版本内容用右侧抽屉 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import DetailDrawer from '@/components/pc/DetailDrawer/DetailDrawer.vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import PublishDetailPc from './PublishDetailPc.vue'
import type {HistoryItem} from './usePublishPage'
import type {PublishPageState} from './usePublishPage'

defineOptions({inheritAttrs: false})
const props = defineProps<PublishPageState>()
const {t} = useI18n()
const state = useViewProps(props)

function versionLabel(row: HistoryItem): string {
  return t('common.version', {version: row.version_no})
}

/** el-table 插槽里的行是宽松类型：先收敛成 HistoryItem 再交给页面逻辑 */
function asRow(row: unknown): HistoryItem {
  return row as HistoryItem
}
</script>

<template>
  <div class="pub-pc">
    <ListPage
      :rows="state.rows"
      :total="state.total"
      :loading="state.loading"
      :error="state.error"
      :page="state.page"
      :page-size="state.pageSize"
      :action-width="100"
      @update:page="state.page = $event"
      @retry="state.load()"
    >
      <template #search>
        <el-form-item>
          <el-select
            v-model="state.query.status"
            clearable
            :placeholder="t('proxy.publish.filterStatus')"
            @change="state.search()"
          >
            <el-option
              v-for="o in state.statusOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.trigger_type"
            clearable
            :placeholder="t('proxy.publish.filterTrigger')"
            @change="state.search()"
          >
            <el-option
              v-for="o in state.triggerOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item class="span-2">
          <el-date-picker
            v-model="state.rangeDates"
            type="datetimerange"
            value-format="YYYY-MM-DD HH:mm:ss"
            range-separator="—"
            :start-placeholder="t('common.time.start')"
            :end-placeholder="t('common.time.end')"
            @change="state.onRangeDates()"
          />
        </el-form-item>
        <el-form-item>
          <el-input-number
            v-model="state.operator"
            :min="1"
            :controls="false"
            :placeholder="t('proxy.publish.operatorPh')"
            class="pub-pc__operator"
            @change="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
          <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
        </el-form-item>
      </template>

      <template #toolbar>
        <div class="pub-pc__lead">
          <b>{{ t('proxy.publish.listTitle') }}</b>
          <span class="u-muted">{{ t('common.total', {n: state.total}) }}</span>
        </div>
        <el-button :loading="state.loading" @click="state.load()">
          {{ t('common.refresh') }}
        </el-button>
      </template>

      <el-table-column :label="t('proxy.publish.col.version')" width="90">
        <template #default="{row}">
          <b class="u-mono">{{ versionLabel(asRow(row)) }}</b>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.trigger')" width="100" align="center">
        <template #default="{row}">
          <StatusTag v-bind="statusProps('trigger', row.trigger_type)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.status')" width="100" align="center">
        <template #default="{row}">
          <StatusTag v-bind="statusProps('publish', row.status)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.rolled')" width="110" align="center">
        <template #default="{row}">
          <StatusTag v-if="row.rolled_back" tone="warn" :label="t('proxy.publish.rolledYes')" />
          <span v-else class="u-muted">—</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.operator')" width="110" show-overflow-tooltip>
        <template #default="{row}">{{ row.created_by_name || '—' }}</template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.start')" width="190" show-overflow-tooltip>
        <template #default="{row}">
          <span class="u-mono">{{ row.created_at }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.finish')" width="190" show-overflow-tooltip>
        <template #default="{row}">
          <span class="u-mono">{{ row.published_at || t('proxy.publish.notFinished') }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.duration')" width="90">
        <template #default="{row}">{{ state.formatMs(row.duration_ms) || '—' }}</template>
      </el-table-column>
      <el-table-column :label="t('proxy.publish.col.error')" min-width="220" show-overflow-tooltip>
        <template #default="{row}">
          <span :class="row.error_message ? 'pub-pc__err' : 'u-muted'">
            {{ row.error_message || '—' }}
          </span>
        </template>
      </el-table-column>

      <template #actions="{row}">
        <el-button link type="primary" @click="state.openDetail(asRow(row))">
          {{ t('common.detail') }}
        </el-button>
      </template>
    </ListPage>

    <!-- 详情抽屉 -->
    <DetailDrawer
      v-model="state.detailOpen"
      :title="t('proxy.publish.detailTitle')"
      :subtitle="state.detail ? versionLabel(state.detail) : ''"
      :width="640"
    >
      <PublishDetailPc :state="state" />
    </DetailDrawer>

    <!-- 版本内容 -->
    <DetailDrawer v-model="state.contentOpen" :title="state.contentTitle" :width="720">
      <div v-if="state.contentLoading" v-loading="true" class="pub-pc__content">
        <div class="pub-pc__loading"></div>
      </div>
      <pre v-else class="pub-pc__content u-mono">{{ state.contentText }}</pre>
    </DetailDrawer>
  </div>
</template>

<style scoped lang="scss">
.pub-pc {
  height: 100%;
  min-height: 0;
}

.pub-pc__lead {
  display: grid;
  grid-template-columns: max-content max-content;
  align-items: baseline;
  gap: 10px;

  > b {
    font-size: 14px;
  }
}

.pub-pc__operator {
  width: 100%;
}

.pub-pc__err {
  color: #be123c;
}

.pub-pc__content {
  min-height: 240px;
  max-height: 640px;
  margin: 0;
  padding: 12px 14px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid #e6e9f7;
  border-radius: 12px;
  background: #fbfcff;
  font-size: 12px;
  line-height: 1.7;
  color: #3a4150;
  white-space: pre;
}

.pub-pc__loading {
  min-height: 240px;
}
</style>
