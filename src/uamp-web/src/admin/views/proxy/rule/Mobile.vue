<!-- 代理规则管理（手机，Vant）：检索区固定在上（搜索 + 下拉筛选 + 新增），卡片列表下拉刷新、上拉加载；
     编辑与新增从底部弹出，冲突详情从底部弹出，低频操作收进"更多"动作面板 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import CardList from '@/components/mobile/CardList/CardList.vue'
import DetailSheet from '@/components/mobile/DetailSheet/DetailSheet.vue'
import FormSheet from '@/components/mobile/FormSheet/FormSheet.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps, dictLabel, statusProps} from '@/utils/dict'
import type {ActionSheetAction} from 'vant'
import ConflictListMobile from './ConflictListMobile.vue'
import RuleFormMobile from './RuleFormMobile.vue'
import type {ProxyRule, RulePageState} from './useRulePage'

defineOptions({inheritAttrs: false})
const props = defineProps<RulePageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** 列表插槽里的行是宽松类型：先收敛成 ProxyRule 再交给页面逻辑 */
function asRule(row: unknown): ProxyRule {
  return row as ProxyRule
}

/** Vant 下拉项的取值字段是 text：把共用的 {label, value} 选项转成它的形状 */
const activeOpts = computed(() =>
  state.activeFilterOptions.map((o) => ({text: o.label, value: o.value})),
)
const appOpts = computed(() => state.appFilterOptions.map((o) => ({text: o.label, value: o.value})))
const statusOpts = computed(() =>
  state.statusFilterOptions.map((o) => ({text: o.label, value: o.value})),
)

function onSheetSelect(action: ActionSheetAction) {
  void state.pickSheet(String((action as {key?: string}).key ?? ''))
}
</script>

<template>
  <div class="rule-m">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0"
      :error="state.error"
      @refresh="state.refresh()"
      @load="state.loadMore()"
    >
      <template #search>
        <van-search
          v-model="state.query.keyword"
          shape="round"
          :placeholder="t('proxy.rule.searchPh')"
          @search="state.search()"
          @clear="state.search()"
        />
        <van-dropdown-menu>
          <van-dropdown-item v-model="state.query.application_id" :options="appOpts" />
          <van-dropdown-item v-model="state.activeFilter" :options="activeOpts" />
          <van-dropdown-item v-model="state.query.config_status" :options="statusOpts" />
        </van-dropdown-menu>
        <div v-if="state.canCreate" class="rule-m__create">
          <van-button plain type="primary" icon="plus" @click="state.openCreate()">
            {{ t('proxy.rule.create') }}
          </van-button>
        </div>
      </template>

      <p class="rule-m__count u-muted">{{ t('common.total', {n: state.total}) }}</p>

      <div
        v-for="row in state.rows"
        :key="row.id"
        class="rcard"
        :class="{'rcard--conflict': state.hasConflict(row)}"
      >
        <div class="rcard__top">
          <div class="rcard__title">
            <b>{{ row.name }}</b>
            <i>{{ row.app_name }}</i>
          </div>
          <button
            v-if="state.hasConflict(row)"
            type="button"
            class="rcard__flag"
            @click="state.openConflictDetail(asRule(row))"
          >
            <StatusTag v-bind="statusProps('config', row.config_status)" />
          </button>
          <StatusTag v-else v-bind="statusProps('config', row.config_status)" />
        </div>

        <div class="rcard__fields">
          <span class="rcard__wide">
            <i>{{ t('proxy.rule.col.path') }}</i>
            <b class="u-mono">
              {{ row.access_path }}
              <em v-if="row.is_primary">{{ t('proxy.rule.primary') }}</em>
            </b>
          </span>
          <span class="rcard__wide">
            <i>{{ t('proxy.rule.col.target') }}</i>
            <b class="u-mono">{{ state.targetText(asRule(row)) }}</b>
          </span>
          <span>
            <i>{{ t('proxy.rule.col.mode') }}</i>
            <b>{{ dictLabel('pathMode', row.path_mode) }}</b>
          </span>
          <span>
            <i>{{ t('proxy.rule.col.active') }}</i>
            <van-switch
              v-if="state.canEnable"
              :model-value="row.is_active"
              size="20px"
              :loading="state.switchBusyId === row.id"
              :aria-label="t('proxy.rule.col.active')"
              @update:model-value="state.toggleActive(asRule(row))"
            />
            <b v-else>{{ activeProps(row.is_active).label }}</b>
          </span>
        </div>

        <div class="rcard__acts">
          <van-button
            v-if="state.canUpdate"
            plain
            type="primary"
            @click="state.openEdit(asRule(row))"
          >
            {{ t('common.edit') }}
          </van-button>
          <van-button
            plain
            type="primary"
            icon="ellipsis"
            class="rcard__more"
            :aria-label="t('common.more')"
            @click="state.openSheet(asRule(row))"
          />
        </div>
      </div>

      <div v-if="state.error" class="rule-m__retry">
        <van-button size="small" plain type="primary" @click="state.load()">
          {{ t('common.retry') }}
        </van-button>
      </div>
    </CardList>

    <!-- 更多操作 -->
    <van-action-sheet
      :show="state.sheetOpen"
      :actions="state.sheetActions"
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="onSheetSelect"
      @cancel="state.sheetOpen = false"
      @update:show="state.sheetOpen = $event"
    />

    <!-- 新增 / 编辑：底部表单弹层 -->
    <FormSheet
      v-model="state.formOpen"
      :title="state.formTitle"
      :saving="state.saving"
      :dirty="state.dirty"
      @submit="state.submit()"
    >
      <RuleFormMobile :state="state" />
    </FormSheet>

    <!-- 冲突详情：底部弹层 -->
    <DetailSheet
      v-model="state.conflictOpen"
      :title="t('proxy.rule.conflictTitle')"
      :subtitle="state.conflictPath"
    >
      <ConflictListMobile :state="state" />
    </DetailSheet>
  </div>
</template>

<style scoped lang="scss">
.rule-m {
  height: 100%;
  min-height: 0;
}

.rule-m__create {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  padding: 4px 16px 10px;

  :deep(.van-button) {
    height: 40px;
  }
}

.rule-m__count {
  margin: 10px 16px 0;
  font-size: 12px;
}

.rule-m__retry {
  display: grid;
  justify-content: center;
  padding: 10px 0 4px;
}

.rcard {
  margin: 8px 16px 0;
  padding: 12px 12px 0;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 93%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -26px rgb(76 81 191 / 50%);

  &--conflict {
    border-color: #fbd3cd;
    background: #fffaf6;
  }
}

.rcard__top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 10px;
}

.rcard__title {
  display: grid;
  min-width: 0;

  b {
    overflow: hidden;
    font-size: 15px;
    font-weight: 700;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  i {
    overflow: hidden;
    font-size: 12px;
    font-style: normal;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.rcard__flag {
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
}

.rcard__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 12px;
  margin-top: 8px;

  > span {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: center;
    gap: 6px;
    min-width: 0;
    font-size: 12.5px;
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

    em {
      display: inline-block;
      margin-left: 4px;
      padding: 0 5px;
      border-radius: 6px;
      font-size: 10.5px;
      font-style: normal;
      font-weight: 600;
      color: #4338ca;
      background: #e4e7ff;
      vertical-align: 1px;
    }
  }
}

.rcard__wide {
  grid-column: 1 / -1;
}

.rcard__acts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 10px;
  padding: 10px 0;
  border-top: 1px dashed #e8ebf5;

  :deep(.van-button) {
    height: 40px;
  }

  // 只有一个按钮（没有编辑权限）时占满一行
  > :only-child {
    grid-column: 1 / -1;
  }
}
</style>
