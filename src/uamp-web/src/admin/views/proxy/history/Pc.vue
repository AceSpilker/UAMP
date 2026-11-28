<!-- 配置历史版本（PC 与平板，Element Plus）：成功版本列表；查看内容、版本对比（ConfigDiff + 规则级变更）与回滚都用抽屉 / 对话框 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import DetailDrawer from '@/components/pc/DetailDrawer/DetailDrawer.vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import ConfigDiff from '@/components/common/ConfigDiff/ConfigDiff.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {Change, HistoryItem} from './useHistoryPage'
import type {HistoryPageState} from './useHistoryPage'

defineOptions({inheritAttrs: false})
const props = defineProps<HistoryPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** el-table 插槽里的行是宽松类型：先收敛成 HistoryItem 再交给页面逻辑 */
function asRow(row: unknown): HistoryItem {
  return row as HistoryItem
}

/** 修改类变更的逐字段说明 */
function fieldSummary(change: Change): string {
  return (change.fields ?? [])
    .map((f) => `${f.name}: ${String(f.old)} → ${String(f.new)}`)
    .join(' · ')
}
</script>

<template>
  <div class="his-pc">
    <ListPage
      :rows="state.rows"
      :total="state.total"
      :loading="state.loading"
      :error="state.error"
      :page="state.page"
      :page-size="state.pageSize"
      :action-width="160"
      @update:page="state.page = $event"
      @retry="state.load()"
    >
      <template #toolbar>
        <div class="his-pc__lead">
          <b>{{ t('proxy.history.listTitle') }}</b>
          <span class="u-muted">{{ t('common.total', {n: state.total}) }}</span>
        </div>
        <el-button :loading="state.loading" @click="state.load()">
          {{ t('common.refresh') }}
        </el-button>
      </template>

      <el-table-column :label="t('proxy.history.col.version')" width="110">
        <template #default="{row}">
          <span class="his-pc__ver">
            <b class="u-mono">{{ state.versionLabel(row.version_no) }}</b>
            <StatusTag v-if="row.is_current" tone="ok" :label="t('common.current')" />
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.history.col.rules')" width="90" align="center">
        <template #default="{row}">{{ row.rule_count }}</template>
      </el-table-column>
      <el-table-column :label="t('proxy.history.col.size')" width="100">
        <template #default="{row}">{{ state.sizeText(row.content_size) }}</template>
      </el-table-column>
      <el-table-column :label="t('proxy.history.col.time')" min-width="190" show-overflow-tooltip>
        <template #default="{row}">
          <span class="u-mono">{{ row.published_at || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('proxy.history.col.by')" min-width="120" show-overflow-tooltip>
        <template #default="{row}">{{ row.created_by_name || '—' }}</template>
      </el-table-column>
      <el-table-column :label="t('proxy.history.col.current')" width="100" align="center">
        <template #default="{row}">
          <StatusTag v-if="row.is_current" tone="ok" :label="t('common.current')" />
          <span v-else class="u-muted">—</span>
        </template>
      </el-table-column>

      <template #actions="{row}">
        <el-button link type="primary" @click="state.openContent(asRow(row))">
          {{ t('proxy.history.viewContent') }}
        </el-button>
        <el-button link type="primary" @click="state.openDiff(asRow(row))">
          {{ t('proxy.history.diffBtn') }}
        </el-button>
        <el-button
          v-if="state.canRollback && !row.is_current"
          link
          type="danger"
          :loading="state.rollbackBusyId === row.id"
          @click="state.askRollback(asRow(row))"
        >
          {{ t('proxy.history.rollbackBtn') }}
        </el-button>
      </template>
    </ListPage>

    <!-- 版本内容 -->
    <DetailDrawer v-model="state.contentOpen" :title="state.contentTitle" :width="720">
      <div v-if="state.contentLoading" v-loading="true" class="his-pc__content">
        <div class="his-pc__loading"></div>
      </div>
      <pre v-else class="his-pc__content u-mono">{{ state.contentText }}</pre>
    </DetailDrawer>

    <!-- 版本对比：内容逐行 + 规则级变更 -->
    <DetailDrawer
      v-model="state.diffOpen"
      :title="t('proxy.history.diffTitle')"
      :subtitle="
        state.diffOldTitle && state.diffNewTitle
          ? `${state.diffOldTitle} → ${state.diffNewTitle}`
          : ''
      "
      :width="860"
    >
      <div class="his-pc__diff">
        <div class="his-pc__pick">
          <span class="u-muted">{{ t('proxy.history.diffWith') }}</span>
          <el-select
            :model-value="state.againstId ?? undefined"
            :placeholder="t('proxy.history.diffPickPh')"
            class="his-pc__pick-select"
            @update:model-value="state.setAgainst(Number($event))"
          >
            <el-option
              v-for="o in state.againstOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </div>

        <div v-if="state.diffLoading" class="his-pc__diff-loading">
          <p class="u-muted">{{ t('proxy.history.diffLoading') }}</p>
        </div>
        <div v-else-if="state.diffError" class="his-pc__diff-error" role="alert">
          <p>{{ state.diffError }}</p>
          <el-button
            type="primary"
            plain
            :disabled="state.againstId === null"
            @click="state.againstId !== null && state.setAgainst(state.againstId)"
          >
            {{ t('common.retry') }}
          </el-button>
        </div>
        <template v-else>
          <ConfigDiff
            :old-text="state.diffOldText"
            :new-text="state.diffNewText"
            :old-title="state.diffOldTitle"
            :new-title="state.diffNewTitle"
            only-changes
          />
          <div class="his-pc__changes">
            <div class="his-pc__changes-head">
              <b>{{ t('proxy.history.changesTitle') }}</b>
            </div>
            <p v-if="state.diffChanges.length === 0" class="u-muted">
              {{ t('proxy.history.changesNone') }}
            </p>
            <ul v-else class="his-pc__change-list">
              <li v-for="(c, i) in state.diffChanges" :key="i">
                <StatusTag v-bind="statusProps('change', c.type)" />
                <span class="u-mono">{{ c.access_path }}</span>
                <el-tooltip
                  :content="`${c.app_code}${fieldSummary(c) ? ` · ${fieldSummary(c)}` : ''}`"
                  placement="top"
                  :show-after="200"
                >
                  <span class="his-pc__change-desc">
                    {{ c.app_code
                    }}<template v-if="fieldSummary(c)"> · {{ fieldSummary(c) }}</template>
                  </span>
                </el-tooltip>
              </li>
            </ul>
          </div>
        </template>
      </div>
    </DetailDrawer>

    <!-- 回滚失败：与发布同一套错误处理；30012 用最高级别样式 -->
    <el-dialog
      :model-value="state.failureOpen"
      width="560px"
      align-center
      :title="t('proxy.history.rollbackTitle')"
      @update:model-value="state.closeFailure()"
    >
      <div
        v-if="state.failure"
        class="his-pc__fail"
        :class="{'his-pc__fail--fatal': state.failure.fatal}"
        role="alert"
      >
        <p class="his-pc__fail-text">{{ state.failure.text }}</p>
        <p v-if="state.failure.detail" class="his-pc__fail-detail">{{ state.failure.detail }}</p>
        <pre v-if="state.failure.output" class="his-pc__pre u-mono">{{ state.failure.output }}</pre>
        <ul v-if="state.failure.steps.length > 0" class="his-pc__steps">
          <li v-for="(st, i) in state.failure.steps" :key="i">
            <span>{{ t(`proxy.publish.step.${st.step}`) }}</span>
            <StatusTag
              tone="ok"
              :label="st.ok ? t('common.status.result.success') : t('common.status.result.failed')"
            />
          </li>
        </ul>
      </div>
      <template #footer>
        <el-button type="primary" @click="state.closeFailure()">{{ t('common.close') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
.his-pc {
  height: 100%;
  min-height: 0;
}

.his-pc__lead {
  display: grid;
  grid-template-columns: max-content max-content;
  align-items: baseline;
  gap: 10px;

  > b {
    font-size: 14px;
  }
}

.his-pc__ver {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 6px;
}

.his-pc__content {
  // 随抽屉高度撑满：短内容留白由抽屉兜底，长内容由抽屉 body 唯一滚动容器滚动
  min-height: 100%;
  margin: 0;
  padding: 12px 14px;
  overscroll-behavior: contain;
  border: 1px solid #e6e9f7;
  border-radius: 12px;
  background: #fbfcff;
  font-size: 12px;
  line-height: 1.7;
  color: #3a4150;
  white-space: pre;
}

.his-pc__loading {
  min-height: 240px;
}

.his-pc__diff {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
}

.his-pc__pick {
  display: grid;
  grid-template-columns: max-content minmax(0, 260px);
  align-items: center;
  gap: 10px;
}

.his-pc__pick-select {
  width: 100%;
}

.his-pc__diff-loading {
  display: grid;
  justify-items: center;
  padding: 40px 0;

  p {
    margin: 0;
    font-size: 13px;
  }
}

.his-pc__diff-error {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  gap: 8px;

  p {
    margin: 0;
    font-size: 13px;
    color: #be123c;
  }
}

.his-pc__changes {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}

.his-pc__changes-head {
  font-size: 13px;
  font-weight: 700;
  color: var(--u-text-3);
}

.his-pc__change-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  max-height: 220px;
  margin: 0;
  padding: 0;
  overflow: auto;
  overscroll-behavior: contain;
  list-style: none;

  li {
    display: grid;
    grid-template-columns: max-content max-content minmax(0, 1fr);
    align-items: center;
    gap: 6px 8px;
    padding: 6px 10px;
    border: 1px solid #eef0f8;
    border-radius: 10px;
    background: #fafbff;
    font-size: 12.5px;
  }
}

.his-pc__change-desc {
  min-width: 0;
  overflow: hidden;
  color: var(--u-text-2);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.his-pc__fail {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid #f4bebe;
  border-radius: 12px;
  background: #fff1f2;

  &--fatal {
    border: 2px solid var(--u-danger);
    background: #ffe3e7;
  }
}

.his-pc__fail-text {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: #be123c;
}

.his-pc__fail-detail {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}

.his-pc__pre {
  max-height: 160px;
  margin: 0;
  padding: 8px 10px;
  overflow: auto;
  overscroll-behavior: contain;
  border-radius: 8px;
  background: #fff;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.his-pc__steps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px 12px;
  margin: 0;
  padding: 0;
  list-style: none;

  li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    font-size: 12px;
  }
}
</style>
