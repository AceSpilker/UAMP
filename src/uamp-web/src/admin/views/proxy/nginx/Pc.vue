<!-- Nginx 配置管理（PC 与平板，Element Plus）：状态卡 + 操作按钮 + 配置预览（可切换线上内容）+ 变更清单 + 发布对话框 + 错误日志 -->
<script setup lang="ts">
import {ref} from 'vue'
import {useI18n} from 'vue-i18n'
import LogViewer from '@/components/pc/LogViewer/LogViewer.vue'
import {useViewProps} from '@/composables/useViewProps'
import ChangeListPc from './ChangeListPc.vue'
import PublishDialogPc from './PublishDialogPc.vue'
import type {NginxPageState} from './useNginxPage'

defineOptions({inheritAttrs: false})
const props = defineProps<NginxPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** PC 端日志查看器的"自动滚动到底部"开关（仅本视图使用） */
const logFollow = ref(false)
</script>

<template>
  <div class="ngx">
    <!-- 请求失败：提示 + 重试（已有数据保留在下面） -->
    <div v-if="state.statusError" class="ngx__error" role="alert">
      <el-alert type="error" show-icon :closable="false" :title="state.statusError" />
      <el-button type="primary" @click="state.refreshStatus()">{{ t('common.retry') }}</el-button>
    </div>

    <el-skeleton v-if="state.statusLoading && !state.status" :rows="7" animated />

    <template v-else>
      <!-- 状态卡：对齐原型的五张卡（值与备注超长时省略号截断，悬停看全文） -->
      <div class="ngx__cards">
        <div
          v-for="card in state.cards"
          :key="card.key"
          class="ngx-card"
          :class="`ngx-card--${card.tone}`"
        >
          <i class="ngx-card__label">{{ card.label }}</i>
          <el-tooltip
            :content="card.value"
            :disabled="!card.value"
            placement="top"
            :show-after="200"
          >
            <b class="ngx-card__value">{{ card.value }}</b>
          </el-tooltip>
          <el-tooltip
            :content="card.note ?? ''"
            :disabled="!card.note"
            placement="top"
            :show-after="200"
          >
            <span v-if="card.note" class="ngx-card__note">{{ card.note }}</span>
          </el-tooltip>
        </div>
      </div>

      <!-- 操作按钮：在状态卡下方；发布始终可用，其余按钮按权限显示 -->
      <div class="ngx__bar">
        <div class="ngx__btns">
          <el-button :loading="state.statusLoading" @click="state.refreshStatus()">
            {{ t('proxy.nginx.refresh') }}
          </el-button>
          <el-button plain :loading="state.previewLoading" @click="state.loadPreview()">
            {{ t('proxy.nginx.previewBtn') }}
          </el-button>
          <el-button
            v-if="state.canValidate"
            plain
            :loading="state.validateLoading"
            @click="state.runValidate()"
          >
            {{ t('proxy.nginx.validateBtn') }}
          </el-button>
          <el-button
            v-if="state.canPublish"
            type="primary"
            class="ngx__publish"
            :loading="state.phase === 'validating' || state.phase === 'publishing'"
            :loading-text="t('proxy.nginx.phaseValidating')"
            @click="state.openPublish()"
          >
            {{ t('proxy.nginx.publishBtn') }}
          </el-button>
          <el-button
            v-if="state.canReload"
            plain
            :loading="state.reloadBusy"
            @click="state.reloadNginx()"
          >
            {{ t('proxy.nginx.reloadBtn') }}
          </el-button>
          <el-button v-if="state.canLog" plain @click="state.openLog()">
            {{ t('proxy.nginx.logBtn') }}
          </el-button>
        </div>
        <div class="ngx__links">
          <el-button link type="primary" @click="state.goPublishLog()">
            {{ t('proxy.nginx.toPublish') }}
          </el-button>
          <el-button link type="primary" @click="state.goHistory()">
            {{ t('proxy.nginx.toHistory') }}
          </el-button>
        </div>
      </div>

      <!-- 配置漂移警示 -->
      <el-alert
        v-if="state.drifted"
        type="warning"
        show-icon
        :closable="false"
        :title="t('proxy.nginx.driftAlert')"
      />

      <!-- 校验失败输出（校验按钮的结果） -->
      <div v-if="state.validateOutput" class="ngx__validate" role="alert">
        <b>{{ t('proxy.nginx.validateFailTitle') }}</b>
        <pre class="ngx__pre u-mono">{{ state.validateOutput }}</pre>
      </div>

      <!-- 配置预览 + 变更清单 -->
      <div class="ngx__split">
        <section class="ngx__panel">
          <div class="ngx__panel-bar">
            <el-radio-group v-model="state.viewTab" size="small">
              <el-radio-button value="next">{{ t('proxy.nginx.previewNext') }}</el-radio-button>
              <el-radio-button value="live">{{ t('proxy.nginx.previewLive') }}</el-radio-button>
            </el-radio-group>
            <span class="ngx__panel-meta">{{ state.previewHead }}</span>
          </div>
          <div v-if="state.previewError" class="ngx__panel-error">
            <p>{{ state.previewError }}</p>
            <el-button size="small" type="primary" plain @click="state.loadPreview()">
              {{ t('common.retry') }}
            </el-button>
          </div>
          <pre
            v-else
            v-loading="state.previewLoading"
            class="ngx__code u-mono"
            element-loading-background="rgb(251 252 255 / 80%)"
            >{{
              state.viewTab === 'next'
                ? state.previewText || t('common.noData')
                : state.liveText || t('proxy.nginx.liveNone')
            }}</pre>
        </section>

        <section class="ngx__panel">
          <div class="ngx__panel-bar">
            <b class="ngx__panel-title">{{ t('proxy.nginx.changeTitle') }}</b>
            <span v-if="state.preview" class="u-muted">
              {{ t('proxy.field.ruleCount', {n: state.preview.rule_count}) }}
            </span>
          </div>
          <div v-if="state.preview" class="ngx__changes">
            <ChangeListPc
              :changes="state.preview.changes"
              :conflicts="state.preview.conflicts"
              :precheck="state.preview.precheck"
            />
          </div>
          <div v-else-if="state.previewError" class="ngx__panel-error">
            <p>{{ state.previewError }}</p>
            <el-button size="small" type="primary" plain @click="state.loadPreview()">
              {{ t('common.retry') }}
            </el-button>
          </div>
          <div v-else class="ngx__panel-error">
            <p class="u-muted">{{ t('common.loading') }}</p>
          </div>
          <el-tooltip
            v-if="state.preview"
            :content="`${t('proxy.field.contentHash')}: ${state.preview.content_hash}`"
            placement="top"
            :show-after="200"
          >
            <p class="ngx__hash u-mono">
              {{ t('proxy.field.contentHash') }}: {{ state.preview.content_hash }}
            </p>
          </el-tooltip>
        </section>
      </div>
    </template>

    <!-- 发布：预览 → 校验 → 确认 → 发布 -->
    <PublishDialogPc :state="state" />

    <!-- 错误日志 -->
    <el-dialog
      v-model="state.logOpen"
      :title="t('proxy.nginx.logTitle')"
      width="760px"
      destroy-on-close
      @open="state.openLog()"
    >
      <LogViewer
        :content="state.logText"
        :loading="state.logLoading"
        :lines="state.logLines"
        :follow="logFollow"
        max-height="480px"
        @update:lines="state.setLogLines($event)"
        @update:follow="logFollow = $event"
        @reload="state.loadLog()"
      />
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/breakpoints' as *;
@use '../../../../styles/mixins' as *;

.ngx {
  @include page;
}

.ngx__bar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 86%);
}

.ngx__btns {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  justify-content: start;
  gap: 10px;

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.ngx__publish {
  background: var(--u-gradient);
  border: 0;
}

.ngx__links {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  gap: 4px;
}

.ngx__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;

  :deep(.el-alert) {
    border-radius: 12px;
  }
}

.ngx__validate {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  padding: 12px 14px;
  border: 1px solid #f4bebe;
  border-radius: 14px;
  background: #fff1f2;

  > b {
    font-size: 13px;
    color: #be123c;
  }
}

.ngx__cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
  gap: 12px;
}

.ngx-card {
  --tone: var(--u-info);

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 86%);
  box-shadow: 0 1px 2px rgb(16 24 40 / 4%);

  &--ok {
    --tone: #15803d;
  }

  &--warn {
    --tone: #b45309;
  }

  &--bad {
    --tone: #be123c;
  }

  &--info {
    --tone: #4338ca;
  }

  &--mute {
    --tone: var(--u-text-3);
  }
}

.ngx-card__label {
  font-size: 11.5px;
  font-style: normal;
  color: var(--u-text-3);
}

.ngx-card__value {
  min-width: 0;
  font-size: 17px;
  line-height: 1.35;
  font-weight: 800;
  color: var(--tone);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ngx-card__note {
  overflow: hidden;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ngx__split {
  display: grid;
  grid-template-columns: 1.25fr 1fr;
  gap: 14px;
  align-items: start;

  @include tablet-down {
    grid-template-columns: minmax(0, 1fr);
  }
}

.ngx__panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 86%);
}

.ngx__panel-bar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 10px;
}

.ngx__panel-title {
  font-size: 13.5px;
}

.ngx__panel-meta {
  min-width: 0;
  overflow: hidden;
  font-size: 12.5px;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ngx__panel-error {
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

.ngx__code {
  max-height: 460px;
  min-height: 220px;
  margin: 0;
  padding: 12px 14px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid #e6e9f7;
  border-radius: 12px;
  background: #fbfcff;
  font-size: 12px;
  line-height: 1.7;
  color: #3a4150;
  white-space: pre;
}

.ngx__changes {
  max-height: 460px;
  overflow: auto;
  overscroll-behavior: contain;
}

.ngx__hash {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  font-size: 12px;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ngx__pre {
  max-height: 220px;
  margin: 0;
  padding: 10px 12px;
  overflow: auto;
  overscroll-behavior: contain;
  border-radius: 10px;
  background: #fff;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
