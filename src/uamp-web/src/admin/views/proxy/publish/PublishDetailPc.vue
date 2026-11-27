<!-- 发布详情（PC，放在 DetailDrawer 里）：摘要 + 分步结果 + 校验输出 + 失败原因 + 版本内容入口 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {PublishPageView} from './usePublishPage'

const props = defineProps<{state: PublishPageView}>()
const {t} = useI18n()
const s = useViewProps(props).state
</script>

<template>
  <div v-if="s.detailLoading" v-loading="true" class="pd">
    <div class="pd__loading"></div>
  </div>
  <div v-else-if="s.detailError" class="pd__error" role="alert">
    <p>{{ s.detailError }}</p>
    <el-button type="primary" plain @click="s.retryDetail()">
      {{ t('common.retry') }}
    </el-button>
  </div>
  <div v-else-if="s.detail" class="pd">
    <dl class="pd__rows">
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.version') }}</dt>
        <dd class="u-mono">{{ t('common.version', {version: s.detail.version_no}) }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.status') }}</dt>
        <dd><StatusTag v-bind="statusProps('publish', s.detail.status)" /></dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.trigger') }}</dt>
        <dd>{{ s.triggerLabel(s.detail.trigger_type) }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.operator') }}</dt>
        <dd>{{ s.detail.created_by_name || '—' }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.start') }}</dt>
        <dd class="u-mono">{{ s.detail.created_at }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.finish') }}</dt>
        <dd class="u-mono">{{ s.detail.published_at || t('proxy.publish.notFinished') }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.duration') }}</dt>
        <dd>{{ s.formatMs(s.detail.duration_ms) || '—' }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.rules') }}</dt>
        <dd>{{ s.detail.rule_count }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.hash') }}</dt>
        <dd class="u-mono pd__hash">{{ s.detail.content_hash }}</dd>
      </div>
      <div class="pd__row">
        <dt>{{ t('proxy.publish.f.rulesHash') }}</dt>
        <dd class="u-mono pd__hash">{{ s.detail.rules_hash }}</dd>
      </div>
      <div v-if="s.detail.rolled_back" class="pd__row">
        <dt>{{ t('proxy.publish.f.rollbackTo') }}</dt>
        <dd>
          <el-button
            v-if="s.detail.rollback_to_id"
            link
            type="primary"
            @click="s.openContent(s.detail!.rollback_to_id!)"
          >
            {{ t('proxy.publish.viewSource') }}
          </el-button>
          <template v-else>—</template>
        </dd>
      </div>
    </dl>

    <template v-if="s.detail.steps.length > 0">
      <div class="pd__sec">{{ t('proxy.publish.stepsTitle') }}</div>
      <el-table :data="s.detail.steps" size="small" class="pd__steps">
        <el-table-column :label="t('proxy.publish.stepCol')" min-width="110">
          <template #default="{row}">{{ s.stepLabel(row.step) }}</template>
        </el-table-column>
        <el-table-column :label="t('proxy.publish.resultCol')" width="90" align="center">
          <template #default="{row}">
            <StatusTag v-bind="statusProps('result', row.ok ? 'success' : 'failed')" />
          </template>
        </el-table-column>
        <el-table-column :label="t('proxy.publish.msCol')" width="100">
          <template #default="{row}">{{
            row.ms !== undefined ? s.formatMs(row.ms) : '—'
          }}</template>
        </el-table-column>
        <el-table-column :label="t('proxy.publish.fileCol')" min-width="220" show-overflow-tooltip>
          <template #default="{row}">
            <span class="u-mono">{{ row.file || '—' }}</span>
          </template>
        </el-table-column>
      </el-table>
    </template>

    <template v-if="s.detail.validation_output">
      <div class="pd__sec">{{ t('proxy.publish.validationTitle') }}</div>
      <pre class="pd__pre u-mono">{{ s.detail.validation_output }}</pre>
    </template>

    <template v-if="s.detail.error_message">
      <div class="pd__sec">{{ t('proxy.publish.errorTitle') }}</div>
      <p class="pd__error-msg">{{ s.detail.error_message }}</p>
    </template>

    <div class="pd__acts">
      <el-button plain @click="s.openContent(s.detail!.id)">
        {{ t('proxy.publish.viewContent') }}
      </el-button>
    </div>
  </div>
</template>

<style scoped lang="scss">
.pd {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;
}

.pd__loading {
  min-height: 200px;
}

.pd__error {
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

.pd__rows {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0;
  margin: 0;
}

.pd__row {
  display: grid;
  grid-template-columns: 110px minmax(0, 1fr);
  align-items: baseline;
  gap: 12px;
  padding: 7px 0;
  border-bottom: 1px dashed #eef0f8;

  dt {
    font-size: 12.5px;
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

.pd__hash {
  font-weight: 500;
  color: var(--u-text-2);
}

.pd__sec {
  margin-top: 4px;
  font-size: 13px;
  font-weight: 700;
  color: var(--u-text-3);
}

.pd__steps {
  width: 100%;

  :deep(.el-table__cell) {
    padding: 6px 0;
  }
}

.pd__pre {
  max-height: 200px;
  margin: 0;
  padding: 10px 12px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 10px;
  background: #fbfcff;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.pd__error-msg {
  margin: 0;
  padding: 10px 12px;
  border: 1px solid #f4bebe;
  border-radius: 10px;
  font-size: 12.5px;
  line-height: 1.6;
  color: #be123c;
  background: #fff1f2;
  overflow-wrap: anywhere;
}

.pd__acts {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  justify-content: start;
  gap: 10px;
  padding-top: 4px;
}
</style>
