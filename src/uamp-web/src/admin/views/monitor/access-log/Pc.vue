<!-- 访问日志（PC 与平板，Element Plus）：ListPage 骨架。时间范围必填（默认最近 7 天），检索区、工具栏、表头、分页固定，只有表体滚动 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {AccessLogPageState} from './useAccessLog'

defineOptions({inheritAttrs: false})
const props = defineProps<AccessLogPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <ListPage
    :rows="state.rows"
    :total="state.total"
    :loading="state.loading"
    :page="state.page"
    :page-size="state.pageSize"
    :error="state.error"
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
        <el-select
          v-model="state.query.application_id"
          clearable
          filterable
          :placeholder="t('monitor.accessLog.appAll')"
        >
          <el-option
            v-for="item in state.appOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-input
          v-model="state.query.session_id"
          clearable
          :placeholder="t('monitor.accessLog.sessionPlaceholder')"
          @keyup.enter="state.search()"
        />
      </el-form-item>
      <el-form-item>
        <el-input
          v-model="state.query.ip"
          clearable
          :placeholder="t('monitor.accessLog.ipPlaceholder')"
          @keyup.enter="state.search()"
        />
      </el-form-item>
      <el-form-item>
        <el-input-number
          class="alog__code"
          :model-value="state.query.status_code === '' ? null : state.query.status_code"
          :min="100"
          :max="599"
          :controls="false"
          :placeholder="t('monitor.accessLog.filterStatus')"
          @update:model-value="state.query.status_code = $event ?? ''"
        />
      </el-form-item>
      <el-form-item>
        <el-select
          v-model="state.query.method"
          clearable
          :placeholder="t('monitor.accessLog.methodAll')"
        >
          <el-option
            v-for="item in state.methodOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-input
          v-model="state.query.path"
          clearable
          :placeholder="t('monitor.accessLog.pathPlaceholder')"
          @keyup.enter="state.search()"
        />
      </el-form-item>
      <el-form-item>
        <el-select
          v-model="state.query.result"
          clearable
          :placeholder="t('monitor.accessLog.resultAll')"
        >
          <el-option
            v-for="item in state.resultOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item class="alog__btns">
        <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
        <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
      </el-form-item>
    </template>

    <template #toolbar>
      <div class="alog__title">
        <b>{{ t('monitor.accessLog.listTitle') }}</b>
        <el-tag size="small" type="info" effect="plain" round>
          {{ t('monitor.accessLog.hintDelay') }}
        </el-tag>
        <span v-if="state.timeInvalid" class="alog__warn">{{
          t('monitor.accessLog.timeRequired')
        }}</span>
      </div>
      <el-button v-if="state.canExport" plain :loading="state.exporting" @click="state.doExport()">
        {{ t('common.export') }}
      </el-button>
    </template>

    <el-table-column :label="t('monitor.field.time')" width="190" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{ formatDateTime(row.request_time, true) }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('monitor.field.app')" width="120" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{ row.app_code ?? '—' }}</span>
      </template>
    </el-table-column>
    <el-table-column
      :label="t('monitor.field.request')"
      min-width="260"
      show-overflow-tooltip
      class-name="alog__req-col"
    >
      <template #default="{row}">
        <span class="u-mono">{{ row.method }} {{ row.path }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('monitor.field.statusCode')" width="90">
      <template #default="{row}">
        <StatusTag :tone="state.statusTone(row.status_code)" :label="String(row.status_code)" />
      </template>
    </el-table-column>
    <el-table-column :label="t('monitor.field.latency')" width="100">
      <template #default="{row}">
        <span class="u-mono">{{ t('common.ms', {n: row.request_ms}) }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('monitor.field.ip')" width="130" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{ row.ip }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('monitor.field.session')" width="150" show-overflow-tooltip>
      <template #default="{row}">
        <el-button
          v-if="row.session_id"
          link
          type="primary"
          class="alog__session"
          :title="t('monitor.accessLog.sessionLink')"
          @click="state.applySession(row.session_id)"
        >
          {{ row.session_id }}
        </el-button>
        <span v-else class="u-mono">—</span>
      </template>
    </el-table-column>
    <!-- 授权码：接口只回 code_id（未鉴权请求为空），原型里的授权码名称没有数据来源 -->
    <el-table-column :label="t('monitor.field.code')" width="110">
      <template #default="{row}">
        <span v-if="row.code_id !== null" class="u-mono">{{ row.code_id }}</span>
        <span v-else class="u-mono">—</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('monitor.field.result')" width="90">
      <template #default="{row}">
        <StatusTag v-bind="statusProps('accessResult', row.result)" />
      </template>
    </el-table-column>
  </ListPage>
</template>

<style scoped lang="scss">
.alog__code {
  width: 100%;

  :deep(.el-input__inner) {
    text-align: left;
  }
}

.alog__btns {
  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.alog__title {
  display: grid;
  grid-template-columns: max-content max-content minmax(0, 1fr);
  align-items: center;
  justify-content: start;
  gap: 10px;
  min-width: 0;
}

.alog__warn {
  font-size: 12.5px;
  color: #b45309;
}

.alog__session {
  max-width: 100%;

  :deep(span) {
    font-family: var(--u-font-mono);
    font-size: 0.92em;
    overflow: hidden;
    text-overflow: ellipsis;
  }
}
</style>
