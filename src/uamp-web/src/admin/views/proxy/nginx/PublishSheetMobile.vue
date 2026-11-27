<!-- 发布配置的底部弹层（手机）：三步进度（校验 → 发布 → 验证）+ 本次变更清单 + 知悉勾选；
     确认发布按钮固定在弹层底部并避开 Home 条 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import ChangeListMobile from './ChangeListMobile.vue'
import type {NginxPageView} from './useNginxPage'

const props = defineProps<{state: NginxPageView}>()
const {t} = useI18n()
const s = useViewProps(props).state

function stepLabel(step: string): string {
  return t(`proxy.publish.step.${step}`)
}
</script>

<template>
  <van-popup
    :show="s.publishOpen"
    position="bottom"
    round
    closeable
    close-icon-position="top-left"
    class="pub-sheet"
    :style="{maxHeight: '92%'}"
    :close-on-popstate="!s.publishBusy"
    @update:show="s.publishOpen = $event"
  >
    <div class="pub-sheet__title" role="heading" aria-level="2">
      {{ t('proxy.nginx.confirmTitle') }}
    </div>
    <div class="pub-sheet__body">
      <van-steps :active="s.stepActive" active-color="#5b6cff" class="pub-sheet__steps">
        <van-step>{{ t('proxy.publish.step.validate') }}</van-step>
        <van-step>{{ t('proxy.publish.step.install') }}</van-step>
        <van-step>{{ t('proxy.publish.step.verify') }}</van-step>
      </van-steps>
      <p class="pub-sheet__sub">{{ s.phaseText || t('proxy.nginx.stepsHint') }}</p>

      <!-- 失败信息：30012 用最高级别的警示样式；30009 提供"重新预览" -->
      <div
        v-if="s.failure"
        class="pub-sheet__fail"
        :class="{'pub-sheet__fail--fatal': s.failure.fatal}"
        role="alert"
      >
        <p class="pub-sheet__fail-text">{{ s.failure.text }}</p>
        <p v-if="s.failure.detail" class="pub-sheet__fail-detail">{{ s.failure.detail }}</p>
        <pre v-if="s.failure.output" class="pub-sheet__pre u-mono">{{ s.failure.output }}</pre>
        <div v-if="s.failure.conflicts.length > 0" class="pub-sheet__conflicts">
          <div v-for="(c, i) in s.failure.conflicts" :key="i" class="pub-sheet__conflict">
            <StatusTag v-bind="statusProps('conflict', c.type)" />
            <span class="u-mono">{{ c.access_path }}</span>
            <span class="pub-sheet__conflict-msg">{{ c.message }}</span>
          </div>
        </div>
        <div v-if="s.failure.steps.length > 0" class="pub-sheet__steps-list">
          <span v-for="(st, i) in s.failure.steps" :key="i" class="pub-sheet__step">
            {{ stepLabel(st.step) }}
            <StatusTag
              tone="ok"
              :label="st.ok ? t('common.status.result.success') : t('common.status.result.failed')"
            />
          </span>
        </div>
        <van-button v-if="s.failure.stale" size="small" plain type="primary" @click="s.rePreview()">
          {{ t('proxy.nginx.rePreview') }}
        </van-button>
      </div>

      <!-- 本次变更清单 -->
      <div v-if="s.preview" class="pub-sheet__changes">
        <ChangeListMobile
          :changes="s.failure?.conflicts.length ? [] : s.preview.changes"
          :conflicts="s.failure?.conflicts ?? s.preview.conflicts"
          :precheck="s.preview.precheck"
        />
      </div>

      <van-checkbox
        v-model="s.ack"
        class="pub-sheet__ack"
        :disabled="!s.canConfirm && !s.publishBusy"
      >
        {{ t('proxy.nginx.ack') }}
      </van-checkbox>
    </div>
    <div class="pub-sheet__bar">
      <van-button
        type="primary"
        block
        round
        :disabled="!s.ack || s.phase !== 'confirming'"
        :loading="s.publishBusy"
        :loading-text="t('proxy.nginx.phasePublishing')"
        @click="s.confirmPublish()"
      >
        {{ t('proxy.nginx.confirmBtn') }}
      </van-button>
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.pub-sheet {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  overflow: hidden;

  :deep(.van-popup__close-icon--top-left) {
    top: 15px;
    left: 14px;
    color: var(--u-text-3);
    font-size: 18px;
  }
}

.pub-sheet__title {
  padding: 16px 44px 10px;
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}

.pub-sheet__body {
  min-height: 0;
  padding: 4px 16px 12px;
  overflow: auto;
  overscroll-behavior: contain;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  align-content: start;
}

.pub-sheet__steps {
  margin: 0;
}

.pub-sheet__sub {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-2);
}

.pub-sheet__fail {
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

.pub-sheet__fail-text {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: #be123c;
}

.pub-sheet__fail-detail {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}

.pub-sheet__pre {
  max-height: 150px;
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

.pub-sheet__conflicts {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 4px;
}

.pub-sheet__conflict {
  display: grid;
  grid-template-columns: max-content max-content minmax(0, 1fr);
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.pub-sheet__conflict-msg {
  min-width: 0;
  overflow-wrap: anywhere;
}

.pub-sheet__steps-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px 10px;
}

.pub-sheet__step {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.pub-sheet__changes {
  min-height: 0;
  overflow: visible;
}

.pub-sheet__ack {
  margin: 2px 2px 0;
  justify-self: start;

  :deep(.van-checkbox__label) {
    font-size: 13px;
    line-height: 1.5;
  }
}

.pub-sheet__bar {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  gap: 10px;
  padding: 10px 16px calc(12px + env(safe-area-inset-bottom));
  border-top: 1px solid #eef0f8;
  background: rgb(255 255 255 / 95%);

  :deep(.van-button) {
    height: 44px;
  }
}
</style>
