<!-- 操作日志（PC 与平板，Element Plus）：ListPage 骨架 + 详情抽屉（脱敏请求参数、错误信息、耗时、追踪号）。只读。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import DetailDrawer from '@/components/pc/DetailDrawer/DetailDrawer.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {OperationLog} from '@/types'
import type {OperationLogPageState} from './useOperationLog'

defineOptions({inheritAttrs: false})
const props = defineProps<OperationLogPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// 模板里拿到的行是表格的宽松类型：在这里收窄成 OperationLog
const asLog = (row: unknown) => row as OperationLog

/** 脱敏后的请求参数：格式化成 JSON 文本（后端解析失败时原样是字符串） */
const paramsText = computed(() => {
  const params = state.detail?.params
  if (params === null || params === undefined) return null
  return typeof params === 'string' ? params : JSON.stringify(params, null, 2)
})
</script>

<template>
  <ListPage
    :rows="state.rows"
    :total="state.total"
    :loading="state.loading"
    :page="state.page"
    :page-size="state.pageSize"
    :error="state.error"
    :action-width="100"
    @update:page="state.page = $event"
    @update:page-size="state.pageSize = $event"
    @search="state.search()"
    @retry="state.load()"
  >
    <template #search>
      <el-form-item>
        <el-select v-model="state.query.preset" @change="state.applyPreset">
          <el-option
            v-for="item in state.presetOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item class="span-2">
        <el-date-picker
          v-model="state.dateRange"
          type="datetimerange"
          value-format="YYYY-MM-DD HH:mm:ss"
          :range-separator="t('common.time.to')"
          :start-placeholder="t('common.time.start')"
          :end-placeholder="t('common.time.end')"
          :disabled="state.query.preset !== 'custom'"
        />
      </el-form-item>
      <el-form-item>
        <el-select v-model="state.query.module" :placeholder="t('system.operationLog.moduleAll')">
          <el-option
            v-for="item in state.moduleOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-input
          v-model="state.query.action"
          clearable
          :placeholder="t('system.operationLog.actionPlaceholder')"
          @keyup.enter="state.search()"
        />
      </el-form-item>
      <el-form-item>
        <el-select v-model="state.query.result" :placeholder="t('system.operationLog.resultAll')">
          <el-option
            v-for="item in state.resultOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item class="span-2">
        <el-input
          v-model="state.query.keyword"
          clearable
          :placeholder="t('system.operationLog.kwPlaceholder')"
          @keyup.enter="state.search()"
          @clear="state.search()"
        />
      </el-form-item>
      <el-form-item class="oplog__btns">
        <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
        <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
      </el-form-item>
    </template>

    <template #toolbar>
      <div class="oplog__title">
        <b>{{ t('system.operationLog.listTitle') }}</b>
        <el-tag size="small" type="info" effect="plain" round>
          {{ t('system.operationLog.defaultHint') }}
        </el-tag>
      </div>
      <span />
    </template>

    <el-table-column :label="t('system.operationLog.col.time')" width="190" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{ formatDateTime(row.created_at, true) }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('system.operationLog.col.admin')" width="110" show-overflow-tooltip>
      <template #default="{row}">{{ state.adminText(asLog(row)) }}</template>
    </el-table-column>
    <el-table-column :label="t('system.operationLog.col.module')" width="96">
      <template #default="{row}">{{ state.moduleLabel(asLog(row).module) }}</template>
    </el-table-column>
    <el-table-column
      :label="t('system.operationLog.col.action')"
      min-width="150"
      show-overflow-tooltip
    >
      <template #default="{row}">
        <span class="u-mono">{{ row.action }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('system.operationLog.col.target')" width="130" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{ state.targetText(asLog(row)) }}</span>
      </template>
    </el-table-column>
    <el-table-column
      :label="t('system.operationLog.col.desc')"
      min-width="220"
      show-overflow-tooltip
    >
      <template #default="{row}">{{ row.description || '—' }}</template>
    </el-table-column>
    <el-table-column :label="t('system.operationLog.col.result')" width="86">
      <template #default="{row}">
        <StatusTag v-bind="statusProps('result', row.result)" />
      </template>
    </el-table-column>
    <el-table-column :label="t('system.operationLog.col.ip')" width="130" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{ row.ip || '—' }}</span>
      </template>
    </el-table-column>

    <template #actions="{row}">
      <el-button link type="primary" @click="state.openDetail(asLog(row))">
        {{ t('system.operationLog.viewDetail') }}
      </el-button>
    </template>
  </ListPage>

  <!-- 操作详情：全部字段 + 脱敏参数 + 错误信息 + 耗时 + 追踪号（可复制） -->
  <DetailDrawer
    v-model="state.detailOpen"
    :title="t('system.operationLog.detail.title')"
    :subtitle="state.detail ? state.detail.action : ''"
    :width="520"
  >
    <div v-loading="state.detailLoading" class="oplog__detail">
      <template v-if="state.detail">
        <dl class="oplog__kv">
          <dt>{{ t('system.operationLog.col.time') }}</dt>
          <dd class="u-mono">{{ formatDateTime(state.detail.created_at, true) }}</dd>
          <dt>{{ t('system.operationLog.col.admin') }}</dt>
          <dd>{{ state.adminText(state.detail) }}</dd>
          <dt>{{ t('system.operationLog.col.module') }}</dt>
          <dd>{{ state.moduleLabel(state.detail.module) }}</dd>
          <dt>{{ t('system.operationLog.col.action') }}</dt>
          <dd>
            <span class="u-mono">{{ state.detail.action }}</span>
          </dd>
          <dt>{{ t('system.operationLog.col.target') }}</dt>
          <dd>
            <span class="u-mono">{{ state.targetText(state.detail) }}</span>
          </dd>
          <dt>{{ t('system.operationLog.col.result') }}</dt>
          <dd>
            <StatusTag v-bind="statusProps('result', state.detail.result)" />
          </dd>
          <dt>{{ t('system.operationLog.detail.statusCode') }}</dt>
          <dd class="u-mono">{{ state.detail.status_code ?? '—' }}</dd>
          <dt>{{ t('system.operationLog.detail.request') }}</dt>
          <dd>
            <span class="u-mono">{{ state.detail.method }} {{ state.detail.path }}</span>
          </dd>
          <dt>{{ t('system.operationLog.col.ip') }}</dt>
          <dd>
            <span class="u-mono">{{ state.detail.ip || '—' }}</span>
          </dd>
          <dt>{{ t('system.operationLog.detail.duration') }}</dt>
          <dd class="u-mono">{{ t('common.ms', {n: state.detail.duration_ms ?? 0}) }}</dd>
          <dt>{{ t('system.operationLog.detail.trace') }}</dt>
          <dd>
            <span class="oplog__trace">
              <span class="u-mono oplog__trace-text">{{ state.detail.trace_id || '—' }}</span>
              <el-button
                v-if="state.detail.trace_id"
                link
                type="primary"
                @click="state.copyTrace()"
              >
                {{ t('common.copy') }}
              </el-button>
            </span>
          </dd>
        </dl>

        <template v-if="state.detail.result === 'failed'">
          <p class="oplog__sec">{{ t('system.operationLog.detail.error') }}</p>
          <p class="oplog__error">{{ state.detail.error_message || '—' }}</p>
        </template>

        <template v-if="state.detail.description">
          <p class="oplog__sec">{{ t('system.operationLog.col.desc') }}</p>
          <p class="oplog__desc">{{ state.detail.description }}</p>
        </template>

        <p class="oplog__sec">{{ t('system.operationLog.detail.params') }}</p>
        <pre v-if="paramsText" class="oplog__json u-mono"><code>{{ paramsText }}</code></pre>
        <p v-else class="oplog__no-params">{{ t('system.operationLog.detail.paramsEmpty') }}</p>
      </template>
    </div>
  </DetailDrawer>
</template>

<style scoped lang="scss">
.oplog__btns {
  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.oplog__title {
  display: grid;
  grid-template-columns: max-content max-content;
  align-items: center;
  justify-content: start;
  gap: 10px;
}

.oplog__detail {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;
  min-height: 120px;
}

.oplog__kv {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 8px 16px;
  margin: 0;
  padding: 12px 14px;
  border: 1px solid #eceefa;
  border-radius: 12px;
  background: #f8f9ff;

  dt {
    font-size: 13px;
    color: var(--u-text-3);
    white-space: nowrap;
  }

  dd {
    min-width: 0;
    margin: 0;
    font-size: 13px;
    font-weight: 600;
    overflow-wrap: anywhere;
  }
}

.oplog__trace {
  display: inline-grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;
}

.oplog__trace-text {
  font-weight: 500;
  overflow-wrap: anywhere;
}

.oplog__sec {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--u-text-2);
}

.oplog__error {
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  font-size: 12.5px;
  line-height: 1.6;
  color: #be123c;
  background: #fff3f4;
  overflow-wrap: anywhere;
}

.oplog__desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}

.oplog__json {
  margin: 0;
  max-height: 320px;
  padding: 10px 12px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 10px;
  background: #fbfcff;
  font-size: 12px;
  line-height: 1.7;
  color: var(--u-text-2);
}

.oplog__no-params {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-3);
}
</style>
