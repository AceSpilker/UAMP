<!-- 发布配置对话框（PC）：三步进度（校验 → 发布 → 验证）+ 变更清单 + 知悉勾选；失败时按错误码给出对应的处理与重试入口 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import ChangeListPc from './ChangeListPc.vue'
import type {NginxPageView} from './useNginxPage'

const props = defineProps<{state: NginxPageView}>()
const {t} = useI18n()
const s = useViewProps(props).state

/** 分步结果的步骤名 */
function stepLabel(step: string): string {
  const key = `proxy.publish.step.${step}`
  return t(key)
}
</script>

<template>
  <el-dialog
    :model-value="s.publishOpen"
    width="620px"
    align-center
    :close-on-click-modal="false"
    :close-on-press-escape="!s.publishBusy"
    :show-close="!s.publishBusy"
    class="pub-dlg"
    @update:model-value="s.publishOpen = $event"
  >
    <template #header>
      <div class="pub-dlg__head">
        <b>{{ t('proxy.nginx.confirmTitle') }}</b>
        <i>{{ t('proxy.nginx.confirmSub') }}</i>
      </div>
    </template>

    <div class="pub-dlg__body">
      <el-steps :active="s.stepActive" simple finish-status="success">
        <el-step :title="t('proxy.publish.step.validate')" />
        <el-step :title="t('proxy.publish.step.install')" />
        <el-step :title="t('proxy.publish.step.verify')" />
      </el-steps>
      <p v-if="s.phaseText" class="pub-dlg__phase">{{ s.phaseText }}</p>

      <!-- 失败信息：30012 用最高级别的警示样式；30009 提供"重新预览" -->
      <div
        v-if="s.failure"
        class="pub-dlg__fail"
        :class="{'pub-dlg__fail--fatal': s.failure.fatal}"
        role="alert"
      >
        <p class="pub-dlg__fail-text">{{ s.failure.text }}</p>
        <p v-if="s.failure.detail" class="pub-dlg__fail-detail">{{ s.failure.detail }}</p>
        <pre v-if="s.failure.output" class="pub-dlg__pre u-mono">{{ s.failure.output }}</pre>
        <ul v-if="s.failure.conflicts.length > 0" class="pub-dlg__conflicts">
          <li v-for="(c, i) in s.failure.conflicts" :key="i">
            <StatusTag v-bind="statusProps('conflict', c.type)" />
            <span class="u-mono">{{ c.access_path }}</span>
            <span>{{ c.message }}</span>
          </li>
        </ul>
        <ul v-if="s.failure.steps.length > 0" class="pub-dlg__steps">
          <li v-for="(st, i) in s.failure.steps" :key="i">
            <span>{{ stepLabel(st.step) }}</span>
            <StatusTag
              tone="ok"
              :label="st.ok ? t('common.status.result.success') : t('common.status.result.failed')"
            />
          </li>
        </ul>
        <el-button v-if="s.failure.stale" size="small" type="primary" plain @click="s.rePreview()">
          {{ t('proxy.nginx.rePreview') }}
        </el-button>
      </div>

      <!-- 变更清单 -->
      <div v-if="s.preview" class="pub-dlg__changes">
        <ChangeListPc
          :changes="s.failure?.conflicts.length ? [] : s.preview.changes"
          :conflicts="s.failure?.conflicts ?? s.preview.conflicts"
          :precheck="s.preview.precheck"
        />
      </div>

      <el-checkbox v-model="s.ack" :disabled="!s.canConfirm && !s.publishBusy">
        {{ t('proxy.nginx.ack') }}
      </el-checkbox>
    </div>

    <template #footer>
      <el-button :disabled="s.publishBusy" @click="s.publishOpen = false">
        {{ t('common.cancel') }}
      </el-button>
      <el-button
        type="primary"
        class="pub-dlg__go"
        :disabled="!s.ack || s.phase !== 'confirming'"
        :loading="s.publishBusy"
        @click="s.confirmPublish()"
      >
        {{ t('proxy.nginx.confirmBtn') }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped lang="scss">
.pub-dlg__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;

  b {
    font-size: 16px;
    font-weight: 800;
  }

  i {
    font-size: 12.5px;
    font-style: normal;
    color: var(--u-text-3);
  }
}

.pub-dlg__body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
}

.pub-dlg__phase {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-2);
}

.pub-dlg__fail {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid #f4bebe;
  border-radius: 12px;
  background: #fff1f2;

  &--fatal {
    border-color: var(--u-danger);
    border-width: 2px;
    background: #ffe3e7;
  }
}

.pub-dlg__fail-text {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: #be123c;
}

.pub-dlg__fail-detail {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}

.pub-dlg__pre {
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

.pub-dlg__conflicts {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;

  li {
    display: grid;
    grid-template-columns: max-content max-content minmax(0, 1fr);
    align-items: center;
    gap: 6px;
    font-size: 12px;
  }
}

.pub-dlg__steps {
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

.pub-dlg__changes {
  max-height: 280px;
  overflow: auto;
  overscroll-behavior: contain;
}

.pub-dlg__go {
  background: var(--u-gradient);
  border: 0;
}
</style>
