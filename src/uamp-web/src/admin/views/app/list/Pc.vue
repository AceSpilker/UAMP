<!-- 应用列表（PC 与平板，Element Plus）：ListPage 骨架（检索、工具栏、表格、分页固定，表体滚动），
     新增 / 编辑用右侧抽屉，分"基本信息"与"接入配置"两段，编辑时附应用图标栏。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {ArrowDown, Plus} from '@element-plus/icons-vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import FormDrawer from '@/components/pc/FormDrawer/FormDrawer.vue'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import AppIconField from './components/AppIconFieldPc.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps, statusProps} from '@/utils/dict'
import type {AppListPageState} from './useAppList'
import type {Application, TargetScheme} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AppListPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** 协议取值（协议字面量，不是界面文案） */
const schemes: TargetScheme[] = ['http', 'https']

/** 路径列的悬浮全文：接入路径 → 目标地址（:// 必须放在脚本里拼，模板属性里的该序列会破坏 vue-tsc 的解析） */
function targetText(row: Application): string {
  const path = row.access_path ?? '—'
  if (!row.target_host) return path
  return `${path} → ${row.target_scheme}://${row.target_host}:${row.target_port}`
}

type RowActionKey = 'probe' | 'enable' | 'disable' | 'check' | 'delete'

interface RowAction {
  key: RowActionKey
  label: string
  danger?: boolean
  divided?: boolean
}

/** "更多"下拉的项：按权限点过滤（编辑 / 代理配置 / 检查在行内，启停的文案随状态变） */
function rowMenu(row: Application): RowAction[] {
  const items: RowAction[] = []
  if (state.canUpdate) items.push({key: 'probe', label: t('app.list.more.probe')})
  if (state.canEnable)
    items.push({
      key: row.is_active ? 'disable' : 'enable',
      label: t(row.is_active ? 'common.disable' : 'common.enable'),
    })
  if (state.canCheck) items.push({key: 'check', label: t('app.list.more.check')})
  if (state.canDelete)
    items.push({key: 'delete', label: t('common.delete'), danger: true, divided: true})
  return items
}

function runRow(key: RowActionKey, row: Application) {
  if (key === 'probe') void state.probeRowIcon(row)
  else if (key === 'enable' || key === 'disable') void state.toggleActive(row)
  else if (key === 'check') void state.checkHealthNow(row)
  else if (key === 'delete') void state.askDelete(row)
}
</script>

<template>
  <div class="app-list">
    <ListPage
      :rows="state.rows"
      :total="state.total"
      :loading="state.loading"
      :page="state.page"
      :page-size="state.pageSize"
      :action-width="210"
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
            :placeholder="t('app.list.searchPlaceholder')"
            clearable
            @keyup.enter="state.search()"
            @clear="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.group_id"
            :placeholder="t('app.list.groupAll')"
            clearable
            @change="state.search()"
          >
            <el-option
              v-for="o in state.groupOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.is_active"
            :placeholder="t('app.list.statusAll')"
            clearable
            @change="state.search()"
          >
            <el-option :label="activeProps(true).label" value="true" />
            <el-option :label="activeProps(false).label" value="false" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
          <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
        </el-form-item>
      </template>

      <template #toolbar>
        <span class="app-list__title">
          <b>{{ t('menu.app.list') }}</b>
          <span class="app-list__total">{{ t('common.total', {n: state.total}) }}</span>
          <el-tag type="success" effect="plain" round size="small">
            {{ t('app.list.enabledCount', {n: state.enabledCount}) }}
          </el-tag>
          <el-tag type="info" effect="plain" round size="small">
            {{ t('app.list.disabledCount', {n: state.disabledCount}) }}
          </el-tag>
        </span>
        <el-button v-if="state.canCreate" type="primary" :icon="Plus" @click="state.openCreate()">
          {{ t('app.list.createApp') }}
        </el-button>
      </template>

      <el-table-column :label="t('app.list.col.app')" min-width="210">
        <template #default="{row}">
          <el-tooltip :content="`${row.name}（${row.code}）`" placement="top" :show-after="200">
            <span class="cell-app">
              <AppIcon :icon="row.icon" :name="row.name" size="sm" />
              <span class="cell-lines">
                <b>{{ row.name }}</b>
                <i class="u-mono">{{ row.code }}</i>
              </span>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column :label="t('app.list.col.path')" min-width="170">
        <template #default="{row}">
          <el-tooltip
            :content="targetText(row as Application)"
            :disabled="!row.target_host"
            placement="top"
            :show-after="200"
          >
            <span class="cell-lines">
              <code class="u-mono">{{ row.access_path ?? '—' }}</code>
              <i v-if="row.target_host" class="u-mono">
                {{ row.target_scheme }}://{{ row.target_host }}:{{ row.target_port }}
              </i>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column :label="t('app.list.col.group')" min-width="100" show-overflow-tooltip>
        <template #default="{row}">{{ row.group_name || t('app.group.ungrouped') }}</template>
      </el-table-column>
      <el-table-column :label="t('app.list.col.config')" width="96">
        <template #default="{row}">
          <StatusTag v-if="row.config_status" v-bind="statusProps('config', row.config_status)" />
          <span v-else>—</span>
        </template>
      </el-table-column>
      <!-- 固定宽度：min-width 列会参与剩余宽度分摊，表格越宽这列越宽；124px 刚好容纳完整日期时间（实测文本 97px + 内边距 24px） -->
      <el-table-column :label="t('app.list.col.health')" width="124">
        <template #default="{row}">
          <el-tooltip
            v-if="row.health.last_error"
            :content="row.health.last_error"
            placement="top"
            :show-after="200"
          >
            <span class="cell-lines">
              <StatusTag v-bind="statusProps('health', row.health.status)" />
              <i>{{ formatDateTime(row.health.last_check_at) || t('common.time.never') }}</i>
            </span>
          </el-tooltip>
          <span v-else class="cell-lines">
            <StatusTag v-bind="statusProps('health', row.health.status)" />
            <i>{{ formatDateTime(row.health.last_check_at) || t('common.time.never') }}</i>
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('app.list.col.enabled')" width="80">
        <template #default="{row}">
          <el-switch
            v-if="state.canEnable"
            :model-value="row.is_active"
            @change="state.toggleActive(row as Application)"
          />
          <StatusTag v-else v-bind="activeProps(row.is_active)" />
        </template>
      </el-table-column>

      <template #actions="{row}">
        <span class="ops">
          <el-button
            v-if="state.canUpdate"
            link
            type="primary"
            @click="state.openEdit(row as Application)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-button
            v-if="state.canUpdate"
            link
            type="primary"
            @click="state.proxyLink(row as Application)"
          >
            {{ t('app.list.more.proxy') }}
          </el-button>
          <el-button
            v-if="state.canCheck && (row as Application).is_active"
            link
            type="primary"
            @click="state.checkHealthNow(row as Application)"
          >
            {{ t('app.list.more.check') }}
          </el-button>
          <el-dropdown v-if="rowMenu(row as Application).length" trigger="click">
            <el-button link type="primary">
              {{ t('common.more') }}
              <el-icon class="el-icon--right"><ArrowDown /></el-icon>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in rowMenu(row as Application)"
                  :key="item.key"
                  :divided="item.divided"
                  :class="{'app-list__danger': item.danger}"
                  @click="runRow(item.key, row as Application)"
                >
                  {{ item.label }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </span>
      </template>
    </ListPage>

    <FormDrawer
      v-model="state.formOpen"
      :title="state.formTitle"
      :saving="state.saving"
      :dirty="state.formDirty"
      :width="600"
      @submit="state.submitForm()"
      @closed="state.resetForm()"
    >
      <el-form class="app-form" label-position="top" @submit.prevent>
        <div class="app-form__sec">{{ t('app.list.form.sectionBasic') }}</div>
        <el-form-item :label="t('app.list.form.name')" required :error="state.fieldErrors.name">
          <el-input
            v-model="state.form.name"
            :placeholder="t('app.list.form.namePlaceholder')"
            maxlength="128"
          />
        </el-form-item>
        <el-form-item
          :label="t('app.list.form.code')"
          :required="state.editingId === null"
          :error="state.fieldErrors.code"
        >
          <el-input
            v-model="state.form.code"
            :placeholder="t('app.list.form.codePlaceholder')"
            :disabled="state.editingId !== null"
            maxlength="64"
            class="u-mono"
          />
        </el-form-item>
        <el-form-item :label="t('app.list.form.group')">
          <el-select v-model="state.form.group_id">
            <el-option
              v-for="o in state.formGroupOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('app.list.form.description')">
          <el-input
            v-model="state.form.description"
            type="textarea"
            :rows="2"
            maxlength="512"
            :placeholder="t('app.list.form.descriptionPlaceholder')"
          />
        </el-form-item>
        <div class="app-form__switches">
          <span class="app-form__switch">
            <el-switch v-model="state.form.show_in_portal" />
            <span>{{ t('app.list.form.showInPortal') }}</span>
          </span>
          <span class="app-form__switch">
            <el-switch v-model="state.form.icon_auto_refresh" />
            <span>{{ t('app.list.form.iconAutoRefresh') }}</span>
          </span>
        </div>
        <div class="app-form__switches">
          <span class="app-form__switch">
            <el-switch v-model="state.form.health_enabled" />
            <span>{{ t('app.list.form.healthEnabled') }}</span>
          </span>
        </div>
        <el-form-item
          v-if="state.form.health_enabled"
          :label="t('app.list.form.healthPath')"
          :error="state.fieldErrors.health_path"
        >
          <el-input v-model="state.form.health_path" class="u-mono" maxlength="128" />
        </el-form-item>

        <div class="app-form__sec">{{ t('app.list.form.sectionAccess') }}</div>
        <el-form-item
          :label="t('app.list.form.accessPath')"
          required
          :error="state.fieldErrors.access_path"
        >
          <el-input
            v-model="state.form.access_path"
            :placeholder="t('app.list.form.accessPathPlaceholder')"
            maxlength="80"
            class="u-mono"
          />
          <span v-if="state.conflictChecking" class="app-form__hint">{{
            t('app.list.form.conflictChecking')
          }}</span>
          <span v-else-if="state.conflict?.ok" class="app-form__hint app-form__hint--ok">
            {{ t('app.list.form.conflictNone') }}
          </span>
          <span
            v-else-if="state.conflict && !state.conflict.ok"
            class="app-form__hint app-form__hint--bad"
          >
            <StatusTag v-bind="statusProps('conflict', state.conflict.conflicts[0]?.type)" />
            {{ state.conflict.conflicts[0]?.message || t('app.list.form.conflictBlocked') }}
          </span>
        </el-form-item>
        <div class="app-form__row">
          <el-form-item :label="t('app.list.form.targetScheme')">
            <el-select v-model="state.form.target_scheme">
              <el-option v-for="scheme in schemes" :key="scheme" :label="scheme" :value="scheme" />
            </el-select>
          </el-form-item>
          <el-form-item
            :label="t('app.list.form.targetPort')"
            :error="state.fieldErrors.target_port"
            required
          >
            <el-input
              v-model="state.form.target_port"
              inputmode="numeric"
              placeholder="8080"
              maxlength="5"
            />
          </el-form-item>
        </div>
        <el-form-item
          :label="t('app.list.form.targetHost')"
          required
          :error="state.fieldErrors.target_host"
        >
          <el-input
            v-model="state.form.target_host"
            :placeholder="t('app.list.form.targetHostPlaceholder')"
            maxlength="253"
            class="u-mono"
          />
          <span
            v-if="state.conflict && !state.conflict.target_allowed && state.conflict.target_message"
            class="app-form__hint app-form__hint--bad"
          >
            {{ state.conflict.target_message }}
          </span>
        </el-form-item>
        <el-form-item
          v-if="state.form.path_mode === 'strip'"
          :label="t('app.list.form.targetPath')"
          :error="state.fieldErrors.target_path"
        >
          <el-input
            v-model="state.form.target_path"
            placeholder="/"
            maxlength="128"
            class="u-mono"
          />
          <span class="app-form__hint">{{ t('app.list.form.targetPathHint') }}</span>
        </el-form-item>
        <el-form-item :label="t('app.list.form.pathMode')">
          <el-radio-group v-model="state.form.path_mode">
            <el-radio-button value="strip">{{ t('common.status.pathMode.strip') }}</el-radio-button>
            <el-radio-button value="keep">{{ t('common.status.pathMode.keep') }}</el-radio-button>
          </el-radio-group>
          <span class="app-form__hint">
            {{
              state.form.path_mode === 'strip'
                ? t('app.list.form.modeStripHint')
                : t('app.list.form.modeKeepHint')
            }}
          </span>
        </el-form-item>
        <div class="app-form__precheck">
          <el-button :loading="state.prechecking" @click="state.runPrecheck()">
            {{ t('app.list.form.precheck') }}
          </el-button>
          <span
            v-if="state.precheck"
            class="app-form__hint"
            :class="state.precheck.reachable ? 'app-form__hint--ok' : 'app-form__hint--bad'"
          >
            {{
              state.precheck.reachable
                ? t('app.list.precheckOk', {ms: state.precheck.latency_ms ?? 0})
                : t('app.list.precheckFail', {error: state.precheck.error ?? ''})
            }}
          </span>
        </div>

        <div class="app-form__sec">{{ t('app.list.iconBlock') }}</div>
        <AppIconField
          :create-mode="state.editingIcon === null"
          :icon="state.editingIcon?.icon ?? ''"
          :app-name="state.form.name"
          :source="state.editingIcon?.source ?? ''"
          :checked-at="state.editingIcon?.checkedAt ?? null"
          :status="state.editingIcon?.status ?? null"
          :error-text="state.editingIcon?.error ?? null"
          :auto-refresh="state.form.icon_auto_refresh"
          :probing="state.iconProbing"
          :uploading="state.iconUploading"
          @probe="state.probeFormIcon()"
          @upload="state.onIconFile($event)"
          @update:auto-refresh="state.form.icon_auto_refresh = $event"
        />

        <p v-if="state.formError" class="app-form__error" role="alert">{{ state.formError }}</p>
      </el-form>
    </FormDrawer>
  </div>
</template>

<style scoped lang="scss">
.app-list {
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

  &__danger {
    color: var(--u-danger);
  }
}

// 图标 + 两行文字的小组合
.cell-app {
  display: inline-grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 10px;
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

.ops {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 4px;

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.app-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;

  &__sec {
    margin: 10px 0 4px;
    padding: 6px 10px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    color: #4338ca;
    background: linear-gradient(90deg, #eef0ff, #f6ecff);
  }

  &__switches {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 8px 16px;
    padding: 4px 0 8px;
  }

  &__switch {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: var(--u-text-2);
  }

  &__row {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  &__hint {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    line-height: 1.6;
    color: var(--u-text-3);

    &--ok {
      color: #15803d;
    }

    &--bad {
      color: #be123c;
    }
  }

  &__precheck {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: center;
    gap: 12px;
    padding-bottom: 8px;
  }

  &__error {
    margin: 8px 0 0;
    font-size: 13px;
    color: var(--u-danger);
  }
}
</style>
