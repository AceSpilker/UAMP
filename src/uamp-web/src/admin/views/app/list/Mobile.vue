<!-- 应用列表（手机，Vant）：CardList 卡片列表（检索区固定、下拉刷新、上拉加载），
     新增 / 编辑用底部弹层，字段与 PC 一致；行内操作是"代理配置 / 检查 + 更多"（编辑等收进更多面板）。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import CardList from '@/components/mobile/CardList/CardList.vue'
import FormSheet from '@/components/mobile/FormSheet/FormSheet.vue'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import AppIconField from './components/AppIconFieldMobile.vue'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps, statusProps} from '@/utils/dict'
import type {AppListPageState} from './useAppList'
import type {Application, TargetScheme} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AppListPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/* ---------- 行内"更多"操作 ---------- */
/** 协议取值（协议字面量，不是界面文案） */
const schemes: TargetScheme[] = ['http', 'https']

/** 卡片耗时：毫秒数或 — */
function latencyText(row: Application): string {
  const ms = row.health.last_latency_ms
  return ms === null || ms === undefined ? '—' : `${ms} ms`
}

interface SheetAction {
  key: 'edit' | 'probe' | 'enable' | 'disable' | 'delete'
  name: string
  color?: string
}

/** 每一行的"更多"面板项：按权限点过滤（代理配置 / 检查在卡片行内，其余收进面板） */
function sheetActionsFor(row: Application): SheetAction[] {
  const items: SheetAction[] = []
  if (state.canUpdate) items.push({key: 'edit', name: t('common.edit')})
  if (state.canUpdate) items.push({key: 'probe', name: t('app.list.more.probe')})
  if (state.canEnable)
    items.push({
      key: row.is_active ? 'disable' : 'enable',
      name: t(row.is_active ? 'common.disable' : 'common.enable'),
    })
  if (state.canDelete) items.push({key: 'delete', name: t('common.delete'), color: '#dc2626'})
  return items
}

const sheetOpen = ref(false)
const sheetRow = ref<Application | null>(null)
const sheetActions = computed<SheetAction[]>(() =>
  sheetRow.value ? sheetActionsFor(sheetRow.value) : [],
)

function openSheet(row: Application) {
  sheetRow.value = row
  sheetOpen.value = true
}

function onSheetSelect(action: SheetAction) {
  const row = sheetRow.value
  sheetOpen.value = false
  if (!row) return
  if (action.key === 'edit') void state.openEdit(row)
  else if (action.key === 'probe') void state.probeRowIcon(row)
  else if (action.key === 'enable' || action.key === 'disable') void state.toggleActive(row)
  else if (action.key === 'delete') void state.askDelete(row)
}

/* ---------- 检索区的下拉筛选 ---------- */
const groupFilterOptions = computed(() => [
  {text: t('app.list.groupAll'), value: ''},
  ...state.groupOptions.map((o) => ({text: o.label, value: o.value})),
])
const statusFilterOptions = computed(() => [
  {text: t('app.list.statusAll'), value: ''},
  {text: activeProps(true).label, value: 'true'},
  {text: activeProps(false).label, value: 'false'},
])

/* ---------- 表单里的分组选择（van-picker） ---------- */
const groupPickOpen = ref(false)
const groupColumns = computed(() =>
  state.formGroupOptions.map((o) => ({text: o.label, value: o.value})),
)
const groupText = computed(
  () =>
    state.formGroupOptions.find((o) => o.value === state.form.group_id)?.label ??
    t('app.group.ungrouped'),
)

function onGroupPick(options: {selectedOptions: Array<{text?: string; value?: number | string}>}) {
  const first = options.selectedOptions?.[0]
  state.form.group_id = typeof first?.value === 'number' ? first.value : 0
  groupPickOpen.value = false
}
</script>

<template>
  <div class="alist">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0"
      :error="state.error"
      :empty-text="t('common.noData')"
      @refresh="state.refresh()"
      @load="state.loadMore()"
    >
      <template #search>
        <van-search
          v-model="state.query.keyword"
          shape="round"
          :placeholder="t('app.list.searchPlaceholder')"
          @search="state.search()"
          @clear="state.search()"
        />
        <div class="alist__filterbar">
          <van-dropdown-menu class="alist__menus">
            <van-dropdown-item
              v-model="state.query.group_id"
              :options="groupFilterOptions"
              @change="state.search()"
            />
            <van-dropdown-item
              v-model="state.query.is_active"
              :options="statusFilterOptions"
              @change="state.search()"
            />
          </van-dropdown-menu>
          <van-button
            v-if="state.canCreate"
            size="small"
            plain
            type="primary"
            icon="plus"
            class="alist__create"
            :aria-label="t('app.list.createApp')"
            @click="state.openCreate()"
          />
        </div>
      </template>

      <article v-for="row in state.rows" :key="row.id" class="alist__card">
        <div class="alist__top">
          <AppIcon :icon="row.icon" :name="row.name" />
          <div class="alist__text">
            <b>{{ row.name }}</b>
            <i class="u-mono">{{ row.code }}</i>
          </div>
          <StatusTag v-if="row.config_status" v-bind="statusProps('config', row.config_status)" />
        </div>
        <div class="alist__fields">
          <span>
            <i>{{ t('app.list.col.path') }}</i>
            <b class="u-mono">{{ row.access_path ?? '—' }}</b>
          </span>
          <span>
            <i>{{ t('app.list.col.group') }}</i>
            <b>{{ row.group_name || t('app.group.ungrouped') }}</b>
          </span>
          <span>
            <i>{{ t('app.list.col.health') }}</i>
            <b><StatusTag v-bind="statusProps('health', row.health.status)" /></b>
          </span>
          <span>
            <i>{{ t('app.list.col.latency') }}</i>
            <b class="u-mono">{{ latencyText(row) }}</b>
          </span>
          <span>
            <i>{{ t('app.list.col.enabled') }}</i>
            <b><StatusTag v-bind="activeProps(row.is_active)" /></b>
          </span>
          <span v-if="row.description" class="wide">
            <i>{{ t('app.field.description') }}</i>
            <b>{{ row.description }}</b>
          </span>
        </div>
        <div class="alist__acts">
          <van-button
            v-if="state.canUpdate"
            size="small"
            plain
            type="primary"
            @click="state.proxyLink(row)"
          >
            {{ t('app.list.more.proxy') }}
          </van-button>
          <van-button
            v-if="state.canCheck"
            size="small"
            plain
            type="primary"
            @click="state.checkHealthNow(row)"
          >
            {{ t('app.list.more.check') }}
          </van-button>
          <van-button
            v-if="sheetActionsFor(row).length"
            size="small"
            plain
            icon="ellipsis"
            @click="openSheet(row)"
          />
        </div>
      </article>
    </CardList>

    <!-- 行内"更多"：从底部弹出 -->
    <van-action-sheet
      :show="sheetOpen"
      :actions="sheetActions"
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="onSheetSelect"
      @update:show="sheetOpen = $event"
    />

    <!-- 新增 / 编辑：底部弹层，字段与 PC 一致 -->
    <FormSheet
      v-model="state.formOpen"
      :title="state.formTitle"
      :saving="state.saving"
      @submit="state.submitForm()"
    >
      <div class="aform">
        <p class="aform__sec">{{ t('app.list.form.sectionBasic') }}</p>
        <van-cell-group inset>
          <van-field
            v-model="state.form.name"
            :label="t('app.list.form.name')"
            :placeholder="t('app.list.form.namePlaceholder')"
            :error-message="state.fieldErrors.name"
            required
            clearable
            maxlength="128"
          />
          <van-field
            v-model="state.form.code"
            :label="t('app.list.form.code')"
            :placeholder="t('app.list.form.codePlaceholder')"
            :error-message="state.fieldErrors.code"
            :required="state.editingId === null"
            :readonly="state.editingId !== null"
            clearable
            maxlength="64"
            class="u-mono"
          />
          <van-field
            :model-value="groupText"
            :label="t('app.list.form.group')"
            readonly
            is-link
            @click="groupPickOpen = true"
          />
          <van-field
            v-model="state.form.description"
            :label="t('app.list.form.description')"
            type="textarea"
            rows="2"
            autosize
            maxlength="512"
            :placeholder="t('app.list.form.descriptionPlaceholder')"
          />
          <van-cell :title="t('app.list.form.showInPortal')">
            <template #right-icon>
              <van-switch v-model="state.form.show_in_portal" size="22px" />
            </template>
          </van-cell>
          <van-cell :title="t('app.list.form.iconAutoRefresh')">
            <template #right-icon>
              <van-switch v-model="state.form.icon_auto_refresh" size="22px" />
            </template>
          </van-cell>
          <van-cell :title="t('app.list.form.healthEnabled')">
            <template #right-icon>
              <van-switch v-model="state.form.health_enabled" size="22px" />
            </template>
          </van-cell>
          <van-field
            v-if="state.form.health_enabled"
            v-model="state.form.health_path"
            :label="t('app.list.form.healthPath')"
            :error-message="state.fieldErrors.health_path"
            class="u-mono"
            maxlength="128"
          />
        </van-cell-group>

        <p class="aform__sec">{{ t('app.list.form.sectionAccess') }}</p>
        <van-cell-group inset>
          <van-field
            v-model="state.form.access_path"
            :label="t('app.list.form.accessPath')"
            :placeholder="t('app.list.form.accessPathPlaceholder')"
            :error-message="state.fieldErrors.access_path"
            required
            class="u-mono"
            clearable
            maxlength="80"
          />
          <div class="aform__tips">
            <span v-if="state.conflictChecking" class="aform__tip">{{
              t('app.list.form.conflictChecking')
            }}</span>
            <span v-else-if="state.conflict?.ok" class="aform__tip aform__tip--ok">
              {{ t('app.list.form.conflictNone') }}
            </span>
            <span
              v-else-if="state.conflict && !state.conflict.ok"
              class="aform__tip aform__tip--bad"
            >
              <StatusTag v-bind="statusProps('conflict', state.conflict.conflicts[0]?.type)" />
              {{ state.conflict.conflicts[0]?.message || t('app.list.form.conflictBlocked') }}
            </span>
          </div>
          <van-field :label="t('app.list.form.targetScheme')">
            <template #input>
              <van-radio-group v-model="state.form.target_scheme" direction="horizontal">
                <van-radio v-for="scheme in schemes" :key="scheme" :name="scheme">{{
                  scheme
                }}</van-radio>
              </van-radio-group>
            </template>
          </van-field>
          <van-field
            v-model="state.form.target_host"
            :label="t('app.list.form.targetHost')"
            :placeholder="t('app.list.form.targetHostPlaceholder')"
            :error-message="state.fieldErrors.target_host"
            required
            class="u-mono"
            clearable
            maxlength="253"
          >
            <template
              v-if="
                state.conflict && !state.conflict.target_allowed && state.conflict.target_message
              "
              #error-message
            >
              {{ state.conflict.target_message }}
            </template>
          </van-field>
          <van-field
            v-model="state.form.target_port"
            :label="t('app.list.form.targetPort')"
            :error-message="state.fieldErrors.target_port"
            type="number"
            required
            maxlength="5"
            placeholder="8080"
          />
          <van-field
            v-if="state.form.path_mode === 'strip'"
            v-model="state.form.target_path"
            :label="t('app.list.form.targetPath')"
            :error-message="state.fieldErrors.target_path"
            placeholder="/"
            class="u-mono"
            maxlength="128"
          />
          <van-field :label="t('app.list.form.pathMode')">
            <template #input>
              <van-radio-group v-model="state.form.path_mode" direction="horizontal">
                <van-radio name="strip">{{ t('common.status.pathMode.strip') }}</van-radio>
                <van-radio name="keep">{{ t('common.status.pathMode.keep') }}</van-radio>
              </van-radio-group>
            </template>
          </van-field>
        </van-cell-group>
        <p class="aform__mode-hint">
          {{
            state.form.path_mode === 'strip'
              ? t('app.list.form.modeStripHint')
              : t('app.list.form.modeKeepHint')
          }}
        </p>
        <div class="aform__precheck">
          <van-button size="small" plain :loading="state.prechecking" @click="state.runPrecheck()">
            {{ t('app.list.form.precheck') }}
          </van-button>
          <span
            v-if="state.precheck"
            class="aform__tip"
            :class="state.precheck.reachable ? 'aform__tip--ok' : 'aform__tip--bad'"
          >
            {{
              state.precheck.reachable
                ? t('app.list.precheckOk', {ms: state.precheck.latency_ms ?? 0})
                : t('app.list.precheckFail', {error: state.precheck.error ?? ''})
            }}
          </span>
        </div>

        <p class="aform__sec">{{ t('app.list.iconBlock') }}</p>
        <div class="aform__icon">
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
        </div>

        <p v-if="state.formError" class="aform__error" role="alert">{{ state.formError }}</p>
      </div>
    </FormSheet>

    <!-- 表单里的分组选择 -->
    <van-popup :show="groupPickOpen" position="bottom" round>
      <van-picker
        :columns="groupColumns"
        :title="t('app.list.form.group')"
        :confirm-button-text="t('common.confirm')"
        :cancel-button-text="t('common.cancel')"
        @confirm="onGroupPick"
        @cancel="groupPickOpen = false"
      />
    </van-popup>
  </div>
</template>

<style scoped lang="scss">
.alist {
  // 检索区：下拉筛选 + 新增入口同一行，不再放常驻的新增按钮块
  &__filterbar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    padding: 0 10px;
    border-bottom: 1px solid #eef0f8;
    background: #fff;
  }

  &__menus {
    min-width: 0;
  }

  &__create {
    height: 40px;
    min-width: 40px;
    padding: 0;

    :deep(.van-button__icon) {
      font-size: 20px;
    }
  }

  &__card {
    margin: 10px 16px 0;
    padding: 12px 12px 0;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 93%);
    box-shadow:
      0 1px 2px rgb(16 24 40 / 4%),
      0 14px 30px -26px rgb(76 81 191 / 50%);
  }

  &__top {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
  }

  &__text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 15px;
      font-weight: 700;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    i {
      font-size: 12px;
      color: var(--u-text-3);
    }
  }

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    margin-top: 8px;

    > span {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      gap: 6px;
      min-width: 0;
      font-size: 12.5px;
    }

    > span.wide {
      grid-column: 1 / -1;
    }

    i {
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
    }

    b {
      min-width: 0;
      font-weight: 600;
      color: var(--u-text-2);
      overflow-wrap: anywhere;
    }
  }

  &__acts {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    justify-content: end;
    gap: 8px;
    margin-top: 10px;
    padding: 10px 0;
    border-top: 1px dashed #e8ebf5;

    :deep(.van-button) {
      height: 40px;
      padding: 0 14px;
    }
  }
}

.aform {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  padding-bottom: 8px;

  &__sec {
    margin: 8px 16px 6px;
    font-size: 13px;
    font-weight: 700;
    color: var(--u-text-3);
  }

  &__tips {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    padding: 0 14px 6px;
  }

  &__tip {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    justify-content: start;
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

  &__mode-hint {
    margin: 4px 32px 0;
    font-size: 12px;
    line-height: 1.6;
    color: var(--u-text-3);
  }

  &__precheck {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: center;
    gap: 12px;
    padding: 10px 16px 0;

    :deep(.van-button) {
      height: 40px;
      padding: 0 14px;
    }
  }

  &__icon {
    padding: 0 4px;
  }

  &__error {
    margin: 10px 16px 0;
    font-size: 13px;
    color: var(--u-danger);
  }
}
</style>
