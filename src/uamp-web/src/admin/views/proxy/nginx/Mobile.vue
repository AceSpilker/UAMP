<!-- Nginx 配置管理（手机，Vant）：状态列表 + 六个快捷操作 + 预览（可切换线上内容）与变更清单上下排列；
     发布流程是底部弹层（校验 → 发布 → 验证 + 知悉勾选），错误日志与行数选择也是底部弹层 -->
<script setup lang="ts">
import {computed, useTemplateRef} from 'vue'
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import {pressAsClick} from '@/utils/dom'
import ChangeListMobile from './ChangeListMobile.vue'
import NginxLogMobile from './NginxLogMobile.vue'
import PublishSheetMobile from './PublishSheetMobile.vue'
import type {NginxPageState} from './useNginxPage'

defineOptions({inheritAttrs: false})
const props = defineProps<NginxPageState>()
const {t} = useI18n()
const state = useViewProps(props)

const scrollEl = useTemplateRef<HTMLElement>('scrollEl')

/** 快捷操作：图标用 Vant 图标名 */
const actions = computed(() => [
  {key: 'preview', icon: 'description', label: t('proxy.nginx.previewBtn')},
  {key: 'validate', icon: 'passed', label: t('proxy.nginx.validateBtn'), show: state.canValidate},
  {key: 'publish', icon: 'upgrade', label: t('proxy.nginx.publishBtn'), show: state.canPublish},
  {key: 'reload', icon: 'exchange', label: t('proxy.nginx.reloadBtn'), show: state.canReload},
  {key: 'log', icon: 'warning-o', label: t('proxy.nginx.logBtn'), show: state.canLog},
  {key: 'refresh', icon: 'replay', label: t('proxy.nginx.refresh')},
])

function onAction(key: string) {
  if (key === 'preview') void state.loadPreview()
  else if (key === 'validate') void state.runValidate()
  else if (key === 'publish') void state.openPublish()
  else if (key === 'reload') void state.reloadNginx()
  else if (key === 'log') state.openLog()
  else if (key === 'refresh') void state.refreshStatus()
}

/** 卡片值的着色与状态卡一致 */
function toneClass(tone: string): string {
  return `ngx-m__value--${tone}`
}
</script>

<template>
  <div class="ngx-m">
    <!-- 外层只负责定位，内层负责滚动：回到顶部挂在外层 -->
    <div class="ngx-m__body">
      <div ref="scrollEl" class="ngx-m__scroll">
        <div v-if="state.statusError" class="ngx-m__error" role="alert">
          <span>{{ state.statusError }}</span>
          <van-button size="small" plain type="primary" @click="state.refreshStatus()">
            {{ t('common.retry') }}
          </van-button>
        </div>

        <van-skeleton v-if="state.statusLoading && !state.status" :row="8" class="ngx-m__skel" />

        <template v-else>
          <!-- 配置漂移警示 -->
          <div v-if="state.drifted" class="ngx-m__drift" role="alert">
            {{ t('proxy.nginx.driftAlert') }}
          </div>

          <!-- 校验失败输出 -->
          <div v-if="state.validateOutput" class="ngx-m__validate">
            <b>{{ t('proxy.nginx.validateFailTitle') }}</b>
            <pre class="ngx-m__pre u-mono">{{ state.validateOutput }}</pre>
          </div>

          <!-- 状态列表：与 PC 的状态卡同一份数据 -->
          <van-cell-group inset class="ngx-m__group">
            <van-cell
              v-for="card in state.cards"
              :key="card.key"
              :title="card.label"
              :label="card.note || undefined"
            >
              <template #value>
                <span class="ngx-m__value" :class="toneClass(card.tone)">{{ card.value }}</span>
              </template>
            </van-cell>
          </van-cell-group>

          <!-- 六个快捷操作 -->
          <van-grid :column-num="3" :border="false" class="ngx-m__quick">
            <van-grid-item
              v-for="act in actions.filter((a) => a.show !== false)"
              :key="act.key"
              :icon="act.icon"
              :text="act.label"
              @click="onAction(act.key)"
            />
          </van-grid>

          <!-- 配置预览：将要发布 / 线上生效 切换 -->
          <div class="ngx-m__card">
            <div class="ngx-m__card-head">
              <div class="ngx-m__tabs">
                <button
                  type="button"
                  class="ngx-m__tab"
                  :class="{'ngx-m__tab--on': state.viewTab === 'next'}"
                  @click="state.viewTab = 'next'"
                >
                  {{ t('proxy.nginx.previewNext') }}
                </button>
                <button
                  type="button"
                  class="ngx-m__tab"
                  :class="{'ngx-m__tab--on': state.viewTab === 'live'}"
                  @click="state.viewTab = 'live'"
                >
                  {{ t('proxy.nginx.previewLive') }}
                </button>
              </div>
              <span class="ngx-m__meta">{{ state.previewHead }}</span>
            </div>
            <div v-if="state.previewError" class="ngx-m__fail">
              <span>{{ state.previewError }}</span>
              <van-button size="small" plain type="primary" @click="state.loadPreview()">
                {{ t('common.retry') }}
              </van-button>
            </div>
            <pre v-else class="ngx-m__code u-mono">{{
              state.viewTab === 'next'
                ? state.previewText || t('common.noData')
                : state.liveText || t('proxy.nginx.liveNone')
            }}</pre>
            <p v-if="state.preview" class="ngx-m__hash u-mono">
              {{ t('proxy.field.contentHash') }}: {{ state.preview.content_hash }}
            </p>
          </div>

          <!-- 变更清单 -->
          <div class="ngx-m__card">
            <div class="ngx-m__card-head">
              <b class="ngx-m__card-title">{{ t('proxy.nginx.changeTitle') }}</b>
              <span v-if="state.preview" class="ngx-m__meta">
                {{ t('proxy.field.ruleCount', {n: state.preview.rule_count}) }}
              </span>
            </div>
            <ChangeListMobile
              v-if="state.preview"
              :changes="state.preview.changes"
              :conflicts="state.preview.conflicts"
              :precheck="state.preview.precheck"
            />
            <p v-else-if="state.previewError" class="ngx-m__fail-text">{{ state.previewError }}</p>
            <p v-else class="ngx-m__fail-text">{{ t('common.loading') }}</p>
          </div>

          <!-- 相关页面入口 -->
          <van-cell-group inset class="ngx-m__group ngx-m__links">
            <van-cell
              :title="t('proxy.nginx.toPublish')"
              is-link
              :border="false"
              @click="state.goPublishLog()"
            />
            <van-cell :title="t('proxy.nginx.toHistory')" is-link @click="state.goHistory()" />
          </van-cell-group>
        </template>

        <div class="ngx-m__bottom"></div>
      </div>
      <van-back-top
        :target="scrollEl"
        :teleport="null"
        :offset="200"
        :right="14"
        :bottom="16"
        :aria-label="t('common.backToTop')"
        role="button"
        tabindex="0"
        @keydown.enter.space.prevent="pressAsClick"
      />
    </div>

    <!-- 发布流程：底部弹层 -->
    <PublishSheetMobile :state="state" />
    <!-- 错误日志：底部弹层 -->
    <NginxLogMobile :state="state" />
  </div>
</template>

<style scoped lang="scss">
.ngx-m {
  display: grid;
  grid-template-rows: minmax(0, 1fr);
  height: 100%;
  min-height: 0;
}

.ngx-m__body {
  position: relative;
  display: grid;
  grid-template-rows: minmax(0, 1fr);
  min-height: 0;
}

.ngx-m__scroll {
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
}

.ngx-m__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;
  margin: 12px 16px 0;
  padding: 9px 12px;
  border-radius: 12px;
  font-size: 13px;
  color: #be123c;
  background: #ffe9ec;
}

.ngx-m__skel {
  margin: 12px 16px 0;
  padding: 16px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 90%);
}

.ngx-m__drift {
  margin: 12px 16px 0;
  padding: 10px 12px;
  border: 1px solid #fbd38d;
  border-radius: 12px;
  font-size: 12.5px;
  line-height: 1.6;
  color: #b45309;
  background: #fff7e0;
}

.ngx-m__validate {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  margin: 10px 16px 0;
  padding: 10px 12px;
  border: 1px solid #f4bebe;
  border-radius: 12px;
  background: #fff1f2;

  > b {
    font-size: 13px;
    color: #be123c;
  }
}

.ngx-m__group {
  margin: 12px 16px 0;
  overflow: hidden;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
}

.ngx-m__value {
  &--ok {
    color: #15803d;
    font-weight: 650;
  }

  &--warn {
    color: #b45309;
    font-weight: 650;
  }

  &--bad {
    color: #be123c;
    font-weight: 650;
  }

  &--info {
    color: #4338ca;
    font-weight: 650;
  }

  &--mute {
    color: var(--u-text-3);
  }
}

.ngx-m__quick {
  margin: 10px 16px 0;
  padding: 4px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 90%);

  :deep(.van-grid-item__icon) {
    font-size: 22px;
    color: var(--u-primary);
  }

  :deep(.van-grid-item__text) {
    margin-top: 6px;
    padding: 0 2px;
    font-size: 12px;
    color: var(--u-text-2);
    word-break: normal;
    overflow-wrap: anywhere;
  }

  :deep(.van-grid-item__content) {
    min-height: 76px;
    padding: 10px 4px;
    background: none;
  }
}

.ngx-m__card {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  margin: 10px 16px 0;
  padding: 12px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 93%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -26px rgb(76 81 191 / 50%);
}

.ngx-m__card-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;
}

.ngx-m__card-title {
  font-size: 13.5px;
}

.ngx-m__tabs {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  gap: 6px;
}

.ngx-m__tab {
  min-height: 36px;
  padding: 0 12px;
  border: 1px solid var(--u-border);
  border-radius: 99px;
  font: inherit;
  font-size: 12.5px;
  color: var(--u-text-2);
  background: #fff;
  cursor: pointer;

  &--on {
    border-color: transparent;
    color: #fff;
    font-weight: 650;
    background: var(--u-gradient);
  }
}

.ngx-m__meta {
  min-width: 0;
  overflow: hidden;
  font-size: 12px;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ngx-m__code {
  max-height: 300px;
  min-height: 160px;
  margin: 0;
  padding: 10px 12px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid #e6e9f7;
  border-radius: 10px;
  background: #fbfcff;
  font-size: 11px;
  line-height: 1.7;
  color: #3a4150;
  white-space: pre;
}

.ngx-m__hash {
  margin: 0;
  font-size: 11.5px;
  color: var(--u-text-3);
  overflow-wrap: anywhere;
}

.ngx-m__fail {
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

.ngx-m__fail-text {
  margin: 0;
  font-size: 12.5px;
  color: var(--u-text-3);
}

.ngx-m__links {
  :deep(.van-cell) {
    font-weight: 600;
  }
}

.ngx-m__bottom {
  height: 12px;
}
</style>
