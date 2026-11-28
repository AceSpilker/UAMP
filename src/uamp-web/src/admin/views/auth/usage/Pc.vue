<!-- 授权使用记录（PC 与平板，Element Plus）：ListPage 骨架，只读。时间范围必填（默认最近 24 小时），
     筛选：关键字、结果、失败原因、授权码、来源 IP 与起止时间；工具栏可导出 Excel。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {Download} from '@element-plus/icons-vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {AuthUsagePageState} from './useAuthUsage'
import type {AuthUsage} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AuthUsagePageState>()
const {t} = useI18n()
const state = useViewProps(props)

function resultProps(row: AuthUsage) {
  return statusProps('result', row.result)
}

function sessionRange(row: AuthUsage): string {
  const from = row.session_started_at ? formatDateTime(row.session_started_at) : '—'
  const to = row.session_ended_at ? formatDateTime(row.session_ended_at) : '—'
  return `${from} ~ ${to}`
}
</script>

<template>
  <div class="usage">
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
      @retry="state.reload()"
    >
      <template #search>
        <el-form-item class="span-2">
          <el-input
            v-model="state.query.keyword"
            :placeholder="t('auth.usage.searchPlaceholder')"
            clearable
            @keyup.enter="state.search()"
            @clear="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.result"
            :placeholder="t('auth.usage.resultAll')"
            clearable
            @change="state.search()"
          >
            <el-option
              v-for="o in state.resultOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.reason"
            :placeholder="t('auth.usage.reasonAll')"
            clearable
            filterable
            @change="state.search()"
          >
            <el-option
              v-for="o in state.reasonOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.code_id"
            :placeholder="t('auth.usage.codeAll')"
            clearable
            filterable
            @change="state.search()"
          >
            <el-option
              v-for="o in state.codeOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="state.query.ip"
            :placeholder="t('auth.usage.ipPlaceholder')"
            clearable
            maxlength="45"
            class="u-mono"
            @keyup.enter="state.search()"
            @clear="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-date-picker
            v-model="state.query.start_time"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            :placeholder="t('common.time.start')"
            clearable
            @change="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-date-picker
            v-model="state.query.end_time"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            :placeholder="t('common.time.end')"
            clearable
            @change="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
          <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
        </el-form-item>
      </template>

      <template #toolbar>
        <span v-if="state.rangeMissing" class="usage__missing" role="alert">
          {{ t('auth.usage.rangeRequired') }}
        </span>
        <span v-else class="usage__title">
          <b>{{ t('menu.auth.usage') }}</b>
          <span class="usage__total">{{ t('common.total', {n: state.total}) }}</span>
        </span>
        <el-button
          v-if="state.canExport"
          plain
          :icon="Download"
          :loading="state.exporting"
          :disabled="!state.rangeOk"
          @click="state.exportCsv()"
        >
          {{ t('auth.usage.exportCsv') }}
        </el-button>
      </template>

      <el-table-column :label="t('auth.usage.col.time')" width="165" show-overflow-tooltip>
        <template #default="{row}">{{ formatDateTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column :label="t('auth.usage.col.code')" min-width="160">
        <template #default="{row}">
          <el-tooltip
            :content="`${row.code_name || '—'}（${row.code_hint}）`"
            placement="top"
            :show-after="200"
          >
            <span class="cell-lines">
              <b>{{ row.code_name || '—' }}</b>
              <i class="u-mono">{{ row.code_hint }}</i>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.usage.col.result')" width="90">
        <template #default="{row}">
          <StatusTag v-bind="resultProps(row as AuthUsage)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.usage.col.reason')" min-width="160" show-overflow-tooltip>
        <template #default="{row}">
          <span v-if="row.reason !== null" class="usage__reason">{{
            state.reasonText(row.reason)
          }}</span>
          <span v-else>—</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.usage.col.ip')" width="130" show-overflow-tooltip>
        <template #default="{row}">
          <code class="u-mono">{{ row.ip }}</code>
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.usage.col.device')" min-width="160" show-overflow-tooltip>
        <template #default="{row}">
          <el-tooltip
            v-if="row.user_agent"
            :content="row.user_agent"
            placement="top"
            :show-after="200"
          >
            <span>{{ row.device || '—' }}</span>
          </el-tooltip>
          <span v-else>{{ row.device || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.usage.col.session')" min-width="210">
        <template #default="{row}">
          <el-tooltip
            v-if="row.session_id"
            :content="`${row.session_id} · ${sessionRange(row as AuthUsage)}`"
            placement="top"
            :show-after="200"
          >
            <span class="cell-lines">
              <b class="u-mono">{{ row.session_id }}</b>
              <i>{{ sessionRange(row as AuthUsage) }}</i>
            </span>
          </el-tooltip>
          <span v-else>—</span>
        </template>
      </el-table-column>
    </ListPage>
  </div>
</template>

<style scoped lang="scss">
.usage {
  &__title {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 10px;

    > b {
      font-size: 15px;
      font-weight: 700;
    }
  }

  &__total {
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__missing {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 6px;
    padding: 4px 12px;
    border: 1px solid #fbe3ad;
    border-radius: 99px;
    font-size: 12.5px;
    color: #b45309;
    background: #fff7e0;
  }

  &__reason {
    font-size: 12.5px;
    color: #be123c;
  }
}

.cell-lines {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 2px;

  b {
    overflow: hidden;
    font-size: 13.5px;
    font-weight: 650;
    line-height: 1.3;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  i {
    overflow: hidden;
    font-size: 11.5px;
    font-style: normal;
    line-height: 1.3;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}
</style>
