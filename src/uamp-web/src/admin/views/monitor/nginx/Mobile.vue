<!-- Nginx 服务状态（手机，Vant）：状态、进程、片段文件、错误日志与页尾的 Agent 信息（原型之外的增强面板）自上而下排列，支持下拉刷新 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import NginxLogMobile from './NginxLogMobile.vue'
import type {NginxProcRow, NginxPageState} from './useNginxStatus'

defineOptions({inheritAttrs: false})
const props = defineProps<NginxPageState>()
const {t} = useI18n()
const state = useViewProps(props)

const runLabel = computed(() => {
  if (state.runState === 'running') return t('dashboard.nginx.running')
  if (state.runState === 'stopped') return t('dashboard.nginx.stopped')
  return t('dashboard.nginx.unknown')
})

const procRole = (row: NginxProcRow) =>
  row.role === 'master' ? t('monitor.nginx.roleMaster') : t('monitor.nginx.roleWorker')
</script>

<template>
  <div class="ngxm">
    <van-pull-refresh
      v-model="state.refreshing"
      :success-text="t('common.success')"
      @refresh="state.refresh()"
    >
      <div class="ngxm__head">
        <span class="ngxm__auto">{{ t('monitor.nginx.autoNote') }}</span>
        <van-button size="small" plain icon="replay" :loading="state.loading" @click="state.load()">
          {{ t('common.refresh') }}
        </van-button>
      </div>

      <div v-if="state.error" class="ngxm__error" role="alert">
        <van-icon name="warning-o" aria-hidden="true" />
        <span class="ngxm__error-text">{{ state.error }}</span>
        <van-button size="small" type="primary" plain @click="state.load()">
          {{ t('common.retry') }}
        </van-button>
      </div>

      <van-skeleton v-if="state.loading && !state.hasData" :row="8" class="ngxm__card" />

      <template v-else>
        <van-notice-bar
          v-if="state.data?.drifted"
          wrapable
          :scrollable="false"
          left-icon="warning-o"
          :text="t('monitor.nginx.driftBanner')"
          class="ngxm__notice"
        />
        <van-notice-bar
          v-if="state.runState === 'unknown'"
          wrapable
          :scrollable="false"
          left-icon="warning-o"
          :text="t('monitor.nginx.noAgent')"
          class="ngxm__notice"
        />

        <!-- 状态 -->
        <van-cell-group inset class="ngxm__group">
          <van-cell :title="t('monitor.nginx.cardRun')" :value="runLabel">
            <template #icon>
              <span
                class="ngxm__dot"
                :class="`ngxm__dot--${state.runState}`"
                aria-hidden="true"
              ></span>
            </template>
            <template #label>{{
              state.data?.master_pid !== null && state.data?.master_pid !== undefined
                ? t('monitor.nginx.masterNote', {pid: state.data.master_pid})
                : t('monitor.nginx.masterNoteUnknown')
            }}</template>
          </van-cell>
          <van-cell :title="t('monitor.nginx.cardVersion')">
            <template #value>{{
              state.data?.version
                ? t('monitor.nginx.versionValue', {version: state.data.version})
                : '—'
            }}</template>
            <template #label>{{
              state.data?.started_at
                ? t('monitor.nginx.startedNote', {time: formatDateTime(state.data.started_at)})
                : '—'
            }}</template>
          </van-cell>
          <van-cell :title="t('monitor.nginx.cardReload')">
            <template #value>{{
              formatDateTime(state.data?.last_reload_at) || t('common.time.never')
            }}</template>
          </van-cell>
          <van-cell :title="t('monitor.nginx.cardFragment')">
            <template #value>{{
              state.data?.current_version !== null && state.data?.current_version !== undefined
                ? t('common.version', {version: state.data.current_version})
                : t('component.nginxCard.noVersion')
            }}</template>
            <template #label>
              <span class="u-mono">{{
                t('monitor.nginx.fragmentNote', {hash: state.data?.current_hash ?? '—'})
              }}</span>
            </template>
          </van-cell>
          <van-cell v-if="state.data?.pending_changes" title="—">
            <template #title>
              <span class="ngxm__pending">{{
                t('dashboard.pendingChanges', {n: state.data.pending_changes})
              }}</span>
            </template>
          </van-cell>
        </van-cell-group>

        <!-- 进程 -->
        <van-cell-group inset :title="t('monitor.nginx.sectionProcess')" class="ngxm__group">
          <van-cell v-for="row in state.procRows" :key="row.key">
            <template #title>
              <span class="ngxm__role" :class="`ngxm__role--${row.role}`">{{ procRole(row) }}</span>
              <span class="ngxm__pid u-mono">{{ row.pid ?? '—' }}</span>
            </template>
            <template #label>
              <span class="u-mono">{{ formatDateTime(row.startedAt, true) || '—' }}</span>
            </template>
            <template #value>{{ t('monitor.nginx.colCount') }} {{ row.count }}</template>
          </van-cell>
          <p v-if="state.procRows.length === 0" class="ngxm__empty">
            {{ t('monitor.nginx.noAgent') }}
          </p>
        </van-cell-group>

        <!-- 片段文件 -->
        <van-cell-group inset :title="t('monitor.nginx.sectionFragment')" class="ngxm__group">
          <van-cell :title="t('monitor.nginx.fragPath')">
            <template #value
              ><span class="u-mono">{{ state.data?.agent?.fragment_path || '—' }}</span></template
            >
          </van-cell>
          <van-cell :title="t('dashboard.nginx.currentVersion')">
            <template #value>{{
              state.data?.current_version !== null && state.data?.current_version !== undefined
                ? t('common.version', {version: state.data.current_version})
                : '—'
            }}</template>
          </van-cell>
          <van-cell :title="t('monitor.nginx.fragHash')">
            <template #value
              ><span class="ngxm__hash u-mono">{{
                state.data?.current_hash || '—'
              }}</span></template
            >
          </van-cell>
          <van-cell :title="t('monitor.nginx.fragWritten')">
            <template #value
              ><span class="u-mono">{{
                formatDateTime(state.data?.fragment_modified_at, true) || '—'
              }}</span></template
            >
          </van-cell>
          <van-cell :title="t('monitor.nginx.fragDrift')">
            <template #value>
              <span :class="state.data?.drifted ? 'ngxm__drift--bad' : 'ngxm__drift'">
                {{
                  state.data?.drifted
                    ? t('monitor.nginx.fragDriftBad')
                    : t('monitor.nginx.fragDriftOk')
                }}
              </span>
            </template>
          </van-cell>
        </van-cell-group>

        <!-- 错误日志尾部：没有 nginx:log:view 权限时不渲染这一段 -->
        <NginxLogMobile
          v-if="state.canViewLog"
          :text="state.logText"
          :lines="state.logLines"
          :loading="state.logLoading"
          :truncated="state.logData?.truncated ?? false"
          @update:lines="state.logLines = $event"
          @reload="state.loadLog()"
        />

        <!-- Agent 信息（只读）：原型之外的增强面板，放到页尾 -->
        <van-cell-group inset :title="t('monitor.nginx.sectionAgent')" class="ngxm__group">
          <van-cell :title="t('monitor.nginx.agentBin')">
            <template #value
              ><span class="u-mono">{{ state.data?.agent?.nginx_bin || '—' }}</span></template
            >
          </van-cell>
          <van-cell :title="t('monitor.nginx.agentEtc')">
            <template #value
              ><span class="u-mono">{{ state.data?.agent?.nginx_etc || '—' }}</span></template
            >
          </van-cell>
          <van-cell :title="t('monitor.nginx.agentPid')">
            <template #value
              ><span class="u-mono">{{ state.data?.agent?.pid_file || '—' }}</span></template
            >
          </van-cell>
          <van-cell :title="t('monitor.nginx.agentErrorLog')">
            <template #value
              ><span class="u-mono">{{ state.data?.agent?.error_log || '—' }}</span></template
            >
          </van-cell>
          <van-cell :title="t('monitor.nginx.allowlist')">
            <template #label>
              <span class="u-mono">{{
                state.data?.agent?.upstream_allowlist.join('、') || '—'
              }}</span>
            </template>
          </van-cell>
          <van-cell :title="t('monitor.nginx.domainAllowlist')">
            <template #label>
              <span class="u-mono">{{
                state.data?.agent?.upstream_domain_allowlist.join('、') || '—'
              }}</span>
            </template>
          </van-cell>
        </van-cell-group>
        <div class="ngxm__bottom"></div>
      </template>
    </van-pull-refresh>
  </div>
</template>

<style scoped lang="scss">
.ngxm {
  min-width: 0;

  &__head {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    padding: 12px 16px 0;
  }

  &__auto {
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__error {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    margin: 10px 16px 0;
    padding: 9px 12px;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #ffe9ec;
  }

  &__error-text {
    min-width: 0;
  }

  &__card {
    margin: 10px 16px 0;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 90%);
  }

  &__notice {
    margin: 10px 16px 0;
    border-radius: 12px;
  }

  &__group {
    margin-top: 10px;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
  }

  &__dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    margin-right: 10px;
    vertical-align: middle;
    border-radius: 50%;
    background: var(--u-info);

    &--running {
      background: #22c55e;
    }

    &--stopped {
      background: #f43f5e;
    }

    &--unknown {
      background: #f59e0b;
    }
  }

  &__pending {
    font-size: 12.5px;
    font-weight: 650;
    color: #b45309;
  }

  &__role {
    display: inline-block;
    padding: 0 8px;
    border: 1px solid #c3caff;
    border-radius: 99px;
    font-size: 11.5px;
    font-weight: 600;
    line-height: 20px;
    color: #4338ca;
    background: #eef0ff;

    &--worker {
      border-color: #d6dde8;
      color: #475569;
      background: #f1f5f9;
    }
  }

  &__pid {
    margin-left: 8px;
    font-weight: 650;
  }

  &__hash {
    font-weight: 500;
    font-size: 11.5px;
  }

  // 漂移行文字
  &__drift {
    font-size: 12px;
    color: #15803d;

    &--bad {
      color: #be123c;
    }
  }

  &__empty {
    margin: 0;
    padding: 14px 16px;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
  }

  &__bottom {
    height: 12px;
  }
}
</style>
