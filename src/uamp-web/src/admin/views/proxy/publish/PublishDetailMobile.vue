<!-- 发布详情（手机，放在 DetailSheet 里）：摘要 + 分步结果 + 校验输出 + 失败原因 + 版本内容入口 -->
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
  <div v-if="s.detailLoading" class="pdm">
    <van-skeleton :row="6" />
  </div>
  <div v-else-if="s.detailError" class="pdm__error" role="alert">
    <span>{{ s.detailError }}</span>
    <van-button size="small" plain type="primary" @click="s.retryDetail()">
      {{ t('common.retry') }}
    </van-button>
  </div>
  <div v-else-if="s.detail" class="pdm">
    <van-cell-group inset class="pdm__group">
      <van-cell :title="t('proxy.publish.f.version')">
        <template #value>
          <b class="u-mono">{{ t('common.version', {version: s.detail.version_no}) }}</b>
        </template>
      </van-cell>
      <van-cell :title="t('proxy.publish.f.status')">
        <template #value><StatusTag v-bind="statusProps('publish', s.detail.status)" /></template>
      </van-cell>
      <van-cell
        :title="t('proxy.publish.f.trigger')"
        :value="s.triggerLabel(s.detail.trigger_type)"
      />
      <van-cell :title="t('proxy.publish.f.operator')" :value="s.detail.created_by_name || '—'" />
      <van-cell :title="t('proxy.publish.f.start')" :value="s.detail.created_at" />
      <van-cell
        :title="t('proxy.publish.f.finish')"
        :value="s.detail.published_at || t('proxy.publish.notFinished')"
      />
      <van-cell
        :title="t('proxy.publish.f.duration')"
        :value="s.formatMs(s.detail.duration_ms) || '—'"
      />
      <van-cell :title="t('proxy.publish.f.rules')" :value="String(s.detail.rule_count)" />
    </van-cell-group>

    <van-cell-group inset class="pdm__group">
      <van-cell :title="t('proxy.publish.f.hash')" :label="s.detail.content_hash" />
      <van-cell :title="t('proxy.publish.f.rulesHash')" :label="s.detail.rules_hash" />
    </van-cell-group>

    <template v-if="s.detail.steps.length > 0">
      <div class="pdm__sec">{{ t('proxy.publish.stepsTitle') }}</div>
      <van-cell-group inset class="pdm__group">
        <van-cell
          v-for="(st, i) in s.detail.steps"
          :key="i"
          :title="s.stepLabel(st.step)"
          :label="st.file || undefined"
          center
        >
          <template #value>
            <span class="pdm__step">
              <span v-if="st.ms !== undefined" class="pdm__ms">{{ s.formatMs(st.ms) }}</span>
              <StatusTag v-bind="statusProps('result', st.ok ? 'success' : 'failed')" />
            </span>
          </template>
        </van-cell>
      </van-cell-group>
    </template>

    <template v-if="s.detail.validation_output">
      <div class="pdm__sec">{{ t('proxy.publish.validationTitle') }}</div>
      <pre class="pdm__pre u-mono">{{ s.detail.validation_output }}</pre>
    </template>

    <template v-if="s.detail.error_message">
      <div class="pdm__sec">{{ t('proxy.publish.errorTitle') }}</div>
      <p class="pdm__errmsg">{{ s.detail.error_message }}</p>
    </template>

    <div class="pdm__acts">
      <van-button plain block type="primary" @click="s.openContent(s.detail!.id)">
        {{ t('proxy.publish.viewContent') }}
      </van-button>
      <van-button
        v-if="s.detail.rolled_back && s.detail.rollback_to_id"
        plain
        block
        type="primary"
        @click="s.openContent(s.detail!.rollback_to_id!)"
      >
        {{ t('proxy.publish.viewSource') }}
      </van-button>
    </div>
  </div>
</template>

<style scoped lang="scss">
.pdm {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 10px;
  padding-bottom: 12px;
}

.pdm__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #be123c;
}

.pdm__group {
  margin: 0;
  overflow: hidden;
  border: 1px solid #e7e9f6;
  border-radius: 14px;

  :deep(.van-cell__value) {
    min-width: 0;
  }

  :deep(.van-cell__label) {
    font-family: var(--u-font-mono);
    font-size: 11.5px;
    overflow-wrap: anywhere;
  }
}

.pdm__sec {
  padding: 6px 18px 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--u-text-3);
}

.pdm__step {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 8px;
}

.pdm__ms {
  font-size: 12px;
  color: var(--u-text-3);
}

.pdm__pre {
  max-height: 200px;
  margin: 0;
  padding: 10px 12px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 10px;
  background: #fbfcff;
  font-size: 11.5px;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.pdm__errmsg {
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

.pdm__acts {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  padding-top: 4px;

  :deep(.van-button) {
    height: 44px;
  }
}
</style>
