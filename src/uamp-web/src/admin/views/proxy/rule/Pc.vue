<!-- 代理规则管理（PC 与平板，Element Plus）：检索区 + 工具栏 + 表格 + 分页；冲突行整行高亮，点状态标签弹出冲突详情 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import FormDrawer from '@/components/pc/FormDrawer/FormDrawer.vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps, statusProps} from '@/utils/dict'
import ConflictListPc from './ConflictListPc.vue'
import RuleFormPc from './RuleFormPc.vue'
import type {ProxyRule} from './useRulePage'
import type {RulePageState} from './useRulePage'

defineOptions({inheritAttrs: false})
const props = defineProps<RulePageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** el-table 插槽里的行是宽松类型：先收敛成 ProxyRule 再交给页面逻辑 */
function asRule(row: unknown): ProxyRule {
  return row as ProxyRule
}
</script>

<template>
  <div class="rule-pc">
    <ListPage
      :rows="state.rows"
      :total="state.total"
      :loading="state.loading"
      :error="state.error"
      :page="state.page"
      :page-size="state.pageSize"
      :action-width="120"
      @update:page="state.page = $event"
      @retry="state.load()"
    >
      <template #search>
        <el-form-item class="span-2">
          <el-input
            v-model="state.query.keyword"
            clearable
            :placeholder="t('proxy.rule.searchPh')"
            @keyup.enter="state.search()"
            @clear="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.application_id"
            clearable
            filterable
            :placeholder="t('proxy.rule.filterApp')"
            @change="state.search()"
          >
            <el-option
              v-for="o in state.appOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.is_active"
            :placeholder="t('proxy.rule.filterActive')"
            @change="state.search()"
          >
            <el-option
              v-for="o in state.activeOptions"
              :key="String(o.value)"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.config_status"
            clearable
            :placeholder="t('proxy.rule.filterStatus')"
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
        <el-form-item class="rule-pc__btns">
          <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
          <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
        </el-form-item>
      </template>

      <template #toolbar>
        <div class="rule-pc__lead">
          <b>{{ t('proxy.rule.listTitle') }}</b>
          <span class="u-muted">{{ t('common.total', {n: state.total}) }}</span>
        </div>
        <div class="rule-pc__acts">
          <el-button :loading="state.checkingRows" @click="state.checkRows()">
            {{ t('proxy.rule.check') }}
          </el-button>
          <el-button v-if="state.canCreate" type="primary" @click="state.openCreate()">
            {{ t('proxy.rule.create') }}
          </el-button>
        </div>
      </template>

      <el-table-column :label="t('proxy.rule.col.name')" min-width="170">
        <template #default="{row}">
          <!-- 原型把所属应用放在规则名称下方的小字里；备注收进悬停 tooltip -->
          <el-tooltip
            :disabled="!asRule(row).remark"
            :content="asRule(row).remark ?? ''"
            placement="top"
            :show-after="200"
          >
            <span class="rule-pc__name">
              <b class="rule-pc__title">{{ row.name }}</b>
              <i class="rule-pc__app">{{ row.app_name }}</i>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.rule.col.path')" min-width="160" show-overflow-tooltip>
        <template #default="{row}">
          <span class="rule-pc__path">
            <span class="u-mono">{{ row.access_path }}</span>
            <el-tag v-if="row.is_primary" size="small" effect="plain" type="info">
              {{ t('proxy.rule.primary') }}
            </el-tag>
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.rule.col.target')" min-width="210" show-overflow-tooltip>
        <template #default="{row}">
          <span class="u-mono">{{ state.targetText(asRule(row)) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.rule.col.mode')" width="110" align="center">
        <template #default="{row}">
          <StatusTag v-bind="statusProps('pathMode', asRule(row).path_mode)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.rule.col.ws')" width="100" align="center">
        <template #default="{row}">
          <StatusTag v-if="row.enable_websocket" tone="info" :label="t('proxy.rule.wsOn')" />
          <span v-else class="u-muted">—</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.rule.col.active')" width="80" align="center">
        <template #default="{row}">
          <el-switch
            v-if="state.canEnable"
            :model-value="row.is_active"
            :loading="state.switchBusyId === row.id"
            :aria-label="t('proxy.rule.col.active')"
            @change="state.toggleActive(asRule(row))"
          />
          <StatusTag v-else v-bind="activeProps(row.is_active)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.rule.col.status')" width="110" align="center">
        <template #default="{row}">
          <el-popover
            v-if="state.hasConflict(asRule(row))"
            placement="left"
            :width="360"
            trigger="click"
            @show="state.openConflictDetail(asRule(row))"
          >
            <template #reference>
              <button type="button" class="rule-pc__flag">
                <StatusTag v-bind="statusProps('config', row.config_status)" />
              </button>
            </template>
            <ConflictListPc :state="state" />
          </el-popover>
          <StatusTag v-else v-bind="statusProps('config', row.config_status)" />
        </template>
      </el-table-column>

      <template #actions="{row}">
        <el-button v-if="state.canUpdate" link type="primary" @click="state.openEdit(asRule(row))">
          {{ t('common.edit') }}
        </el-button>
        <el-button v-if="state.canDelete" link type="danger" @click="state.askRemove(asRule(row))">
          {{ t('common.delete') }}
        </el-button>
      </template>
    </ListPage>

    <!-- 新增 / 编辑：右侧抽屉 -->
    <FormDrawer
      v-model="state.formOpen"
      :title="state.formTitle"
      :saving="state.saving"
      :dirty="state.dirty"
      :width="620"
      @submit="state.submit()"
      @closed="state.resetForm()"
    >
      <RuleFormPc :state="state" />
    </FormDrawer>
  </div>
</template>

<style scoped lang="scss">
.rule-pc {
  height: 100%;
  min-height: 0;
}

.rule-pc__btns {
  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.rule-pc__lead {
  display: grid;
  grid-template-columns: max-content max-content;
  align-items: baseline;
  gap: 10px;
  min-width: 0;

  > b {
    font-size: 14px;
  }
}

.rule-pc__acts {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  gap: 10px;
}

.rule-pc__name {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  min-width: 0;
}

// 名称独占一行、所属应用小字灰字换行展示（与原型一致）；有备注时鼠标悬停出现说明
.rule-pc__title {
  overflow: hidden;
  font-weight: 600;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.rule-pc__app {
  overflow: hidden;
  font-size: 11.5px;
  font-style: normal;
  line-height: 1.4;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.rule-pc__path {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 6px;
}

.rule-pc__target {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 6px;
  min-width: 0;
}

// 冲突行整行高亮：行里有冲突标记时给整行的单元格加浅色底
:deep(.el-table__row:has(.rule-pc__flag)) > .el-table__cell {
  background: #fff8ee;
}

.rule-pc__flag {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  cursor: pointer;
}
</style>
