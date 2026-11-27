<!-- 配置历史版本（手机，Vant）：成功版本卡片列表；内容 / 对比 / 回滚经"更多"动作面板或底部按钮，
     对比在底部弹层里完成（选择版本 + ConfigDiff + 规则级变更） -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import CardList from '@/components/mobile/CardList/CardList.vue'
import ConfigDiff from '@/components/common/ConfigDiff/ConfigDiff.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {ActionSheetAction} from 'vant'
import type {Change, HistoryItem} from './useHistoryPage'
import type {HistoryPageState} from './useHistoryPage'

defineOptions({inheritAttrs: false})
const props = defineProps<HistoryPageState>()
const {t} = useI18n()
const state = useViewProps(props)

const sheetRow = ref<HistoryItem | null>(null)
const sheetOpen = ref(false)
const pickOpen = ref(false)

/** 列表插槽里的行是宽松类型：先收敛成 HistoryItem 再交给页面逻辑 */
function asRow(row: unknown): HistoryItem {
  return row as HistoryItem
}

const sheetActions = computed(() => {
  const row = sheetRow.value
  if (!row) return []
  return [
    {key: 'content', name: t('proxy.history.viewContent')},
    {key: 'diff', name: t('proxy.history.diffBtn')},
    ...(state.canRollback && !row.is_current
      ? [{key: 'rollback', name: t('proxy.history.rollbackBtn'), color: '#dc2626'}]
      : []),
  ]
})

function openSheet(row: HistoryItem) {
  sheetRow.value = row
  sheetOpen.value = true
}

function onSheetSelect(action: ActionSheetAction) {
  const row = sheetRow.value
  const key = String((action as {key?: string}).key ?? '')
  sheetOpen.value = false
  if (!row) return
  if (key === 'content') void state.openContent(asRow(row))
  else if (key === 'diff') void state.openDiff(asRow(row))
  else if (key === 'rollback') void state.askRollback(asRow(row))
}

/** 修改类变更的逐字段说明 */
function fieldSummary(change: Change): string {
  return (change.fields ?? [])
    .map((f) => `${f.name}: ${String(f.old)} → ${String(f.new)}`)
    .join(' · ')
}
</script>

<template>
  <div class="his-m">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0"
      :error="state.error"
      @refresh="state.refresh()"
      @load="state.loadMore()"
    >
      <p class="his-m__count u-muted">{{ t('common.total', {n: state.total}) }}</p>

      <div
        v-for="row in state.rows"
        :key="row.id"
        class="hcard"
        :class="{'hcard--current': row.is_current}"
      >
        <div class="hcard__top">
          <div class="hcard__title">
            <b class="u-mono">{{ state.versionLabel(row.version_no) }}</b>
            <i>{{ row.published_at || '—' }}</i>
          </div>
          <StatusTag v-if="row.is_current" tone="ok" :label="t('common.current')" />
        </div>
        <div class="hcard__fields">
          <span>
            <i>{{ t('proxy.history.col.rules') }}</i>
            <b>{{ row.rule_count }}</b>
          </span>
          <span>
            <i>{{ t('proxy.history.col.size') }}</i>
            <b>{{ state.sizeText(row.content_size) }}</b>
          </span>
          <span>
            <i>{{ t('proxy.history.col.by') }}</i>
            <b>{{ row.created_by_name || '—' }}</b>
          </span>
        </div>
        <div class="hcard__acts">
          <van-button plain type="primary" @click="state.openContent(asRow(row))">
            {{ t('proxy.history.viewContent') }}
          </van-button>
          <van-button
            plain
            type="primary"
            icon="ellipsis"
            class="hcard__more"
            :aria-label="t('common.more')"
            @click="openSheet(asRow(row))"
          />
        </div>
      </div>

      <div v-if="state.error" class="his-m__retry">
        <van-button size="small" plain type="primary" @click="state.load()">
          {{ t('common.retry') }}
        </van-button>
      </div>
    </CardList>

    <!-- 更多操作 -->
    <van-action-sheet
      :show="sheetOpen"
      :actions="sheetActions"
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="onSheetSelect"
      @cancel="sheetOpen = false"
      @update:show="sheetOpen = $event"
    />

    <!-- 版本内容：底部弹层 -->
    <van-popup
      :show="state.contentOpen"
      position="bottom"
      round
      closeable
      close-icon-position="top-left"
      class="his-m__pop"
      :style="{maxHeight: '86%'}"
      @update:show="state.contentOpen = $event"
    >
      <div class="his-m__pop-title" role="heading" aria-level="2">{{ state.contentTitle }}</div>
      <van-skeleton v-if="state.contentLoading" :row="8" class="his-m__skel" />
      <pre v-else class="his-m__code u-mono">{{ state.contentText }}</pre>
    </van-popup>

    <!-- 版本对比：底部弹层（选择对比对象 + 内容逐行 + 规则级变更） -->
    <van-popup
      :show="state.diffOpen"
      position="bottom"
      round
      closeable
      close-icon-position="top-left"
      class="his-m__pop his-m__pop--tall"
      :style="{maxHeight: '92%'}"
      @update:show="state.diffOpen = $event"
    >
      <div class="his-m__pop-title" role="heading" aria-level="2">
        {{ t('proxy.history.diffTitle') }}
      </div>
      <div class="his-m__diff">
        <van-field
          :model-value="state.againstOptions.find((o) => o.value === state.againstId)?.label ?? ''"
          :label="t('proxy.history.diffWith')"
          :placeholder="t('proxy.history.diffPickPh')"
          readonly
          is-link
          @click="pickOpen = true"
        />
        <div v-if="state.diffLoading" class="his-m__loading">
          <p>{{ t('proxy.history.diffLoading') }}</p>
        </div>
        <div v-else-if="state.diffError" class="his-m__diff-error" role="alert">
          <span>{{ state.diffError }}</span>
          <van-button
            size="small"
            plain
            type="primary"
            :disabled="state.againstId === null"
            @click="state.againstId !== null && state.setAgainst(state.againstId)"
          >
            {{ t('common.retry') }}
          </van-button>
        </div>
        <template v-else>
          <ConfigDiff
            :old-text="state.diffOldText"
            :new-text="state.diffNewText"
            :old-title="state.diffOldTitle"
            :new-title="state.diffNewTitle"
            only-changes
          />
          <div class="his-m__changes">
            <b>{{ t('proxy.history.changesTitle') }}</b>
            <p v-if="state.diffChanges.length === 0" class="his-m__none">
              {{ t('proxy.history.changesNone') }}
            </p>
            <div v-else class="his-m__change-list">
              <div v-for="(c, i) in state.diffChanges" :key="i" class="his-m__change">
                <div class="his-m__change-head">
                  <StatusTag v-bind="statusProps('change', c.type)" />
                  <span class="u-mono">{{ c.access_path }}</span>
                </div>
                <p v-if="fieldSummary(c)" class="his-m__change-desc">
                  {{ c.app_code }} · {{ fieldSummary(c) }}
                </p>
                <p v-else class="his-m__change-desc">{{ c.app_code }}</p>
              </div>
            </div>
          </div>
        </template>
      </div>

      <!-- 对比对象选择：滚轮 -->
      <van-popup :show="pickOpen" position="bottom" round teleport="body">
        <van-picker
          :columns="state.againstOptions.map((o) => ({text: o.label, value: o.value}))"
          :model-value="state.againstId !== null ? [state.againstId] : []"
          :title="t('proxy.history.diffWith')"
          :confirm-button-text="t('common.confirm')"
          :cancel-button-text="t('common.cancel')"
          @confirm="
            (e: {selectedValues: (number | string)[]}) => {
              pickOpen = false
              void state.setAgainst(Number(e.selectedValues[0]))
            }
          "
          @cancel="pickOpen = false"
        />
      </van-popup>
    </van-popup>

    <!-- 回滚失败：与发布同一套错误处理；30012 用最高级别样式 -->
    <van-popup
      :show="state.failureOpen"
      position="bottom"
      round
      closeable
      close-icon-position="top-left"
      class="his-m__pop"
      :style="{maxHeight: '80%'}"
      @update:show="state.closeFailure()"
    >
      <div class="his-m__pop-title" role="heading" aria-level="2">
        {{ t('proxy.history.rollbackTitle') }}
      </div>
      <div
        v-if="state.failure"
        class="his-m__fail"
        :class="{'his-m__fail--fatal': state.failure.fatal}"
        role="alert"
      >
        <p class="his-m__fail-text">{{ state.failure.text }}</p>
        <p v-if="state.failure.detail" class="his-m__fail-detail">{{ state.failure.detail }}</p>
        <pre v-if="state.failure.output" class="his-m__fail-pre u-mono">{{
          state.failure.output
        }}</pre>
        <div v-if="state.failure.steps.length > 0" class="his-m__steps">
          <span v-for="(st, i) in state.failure.steps" :key="i" class="his-m__step">
            {{ t(`proxy.publish.step.${st.step}`) }}
            <StatusTag
              tone="ok"
              :label="st.ok ? t('common.status.result.success') : t('common.status.result.failed')"
            />
          </span>
        </div>
        <van-button block plain type="primary" @click="state.closeFailure()">
          {{ t('common.close') }}
        </van-button>
      </div>
    </van-popup>
  </div>
</template>

<style scoped lang="scss">
.his-m {
  height: 100%;
  min-height: 0;
}

.his-m__count {
  margin: 10px 16px 0;
  font-size: 12px;
}

.his-m__retry {
  display: grid;
  justify-content: center;
  padding: 10px 0 4px;
}

.hcard {
  margin: 8px 16px 0;
  padding: 12px 12px 0;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 93%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -26px rgb(76 81 191 / 50%);

  &--current {
    border-color: #b9e3c9;
    background: #f4fcf6;
  }
}

.hcard__top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 10px;
}

.hcard__title {
  display: grid;
  min-width: 0;

  b {
    font-size: 15px;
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

.hcard__fields {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px 12px;
  margin-top: 8px;

  > span {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: baseline;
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
  }
}

.hcard__acts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 10px;
  padding: 10px 0;
  border-top: 1px dashed #e8ebf5;

  :deep(.van-button) {
    height: 40px;
  }

  > :only-child {
    grid-column: 1 / -1;
  }
}

.his-m__pop {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  overflow: hidden;

  :deep(.van-popup__close-icon--top-left) {
    top: 15px;
    left: 14px;
    color: var(--u-text-3);
    font-size: 18px;
  }
}

.his-m__pop--tall {
  grid-template-rows: auto minmax(0, 1fr);
}

.his-m__pop-title {
  padding: 16px 44px 10px;
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}

.his-m__skel {
  padding: 8px 16px 16px;
}

.his-m__code {
  min-height: 200px;
  margin: 0 16px;
  padding: 10px 12px calc(16px + env(safe-area-inset-bottom));
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 12px;
  background: #fbfcff;
  font-size: 11px;
  line-height: 1.7;
  color: #3a4150;
  white-space: pre;
}

.his-m__diff {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  min-height: 0;
  padding: 0 16px calc(16px + env(safe-area-inset-bottom));
  overflow: auto;
  overscroll-behavior: contain;
  align-content: start;
}

.his-m__loading {
  display: grid;
  justify-items: center;
  padding: 32px 0;

  p {
    margin: 0;
    font-size: 13px;
    color: var(--u-text-3);
  }
}

.his-m__diff-error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;

  span {
    font-size: 12.5px;
    color: #be123c;
    overflow-wrap: anywhere;
  }
}

.his-m__changes {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;

  > b {
    font-size: 13px;
    font-weight: 700;
    color: var(--u-text-3);
  }
}

.his-m__none {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-3);
}

.his-m__change-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}

.his-m__change {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 3px;
  padding: 8px 10px;
  border: 1px solid #eef0f8;
  border-radius: 10px;
  background: #fafbff;
}

.his-m__change-head {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
}

.his-m__change-desc {
  margin: 0;
  font-size: 12px;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}

.his-m__fail {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  margin: 0 16px calc(16px + env(safe-area-inset-bottom));
  padding: 12px;
  border: 1px solid #f4bebe;
  border-radius: 12px;
  background: #fff1f2;

  &--fatal {
    border: 2px solid var(--u-danger);
    background: #ffe3e7;
  }
}

.his-m__fail-text {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: #be123c;
}

.his-m__fail-detail {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}

.his-m__fail-pre {
  max-height: 140px;
  margin: 0;
  padding: 8px 10px;
  overflow: auto;
  overscroll-behavior: contain;
  border-radius: 8px;
  background: #fff;
  font-size: 11.5px;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.his-m__steps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px 10px;
}

.his-m__step {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
</style>
