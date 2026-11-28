<!-- Nginx 服务状态（PC 与平板，Element Plus）：四张状态卡、进程表、片段文件、错误日志尾部与页尾的 Agent 信息（原型之外的增强面板）。整页在内容区里滚动，状态每 30 秒自动刷新。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import LogViewer from '@/components/pc/LogViewer/LogViewer.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import type {NginxPageState, NginxProcRow} from './useNginxStatus'

defineOptions({inheritAttrs: false})
const props = defineProps<NginxPageState>()
const {t} = useI18n()
const state = useViewProps(props)

const runLabel = computed(() => {
  if (state.runState === 'running') return t('dashboard.nginx.running')
  if (state.runState === 'stopped') return t('dashboard.nginx.stopped')
  return t('dashboard.nginx.unknown')
})

// 模板里拿到的行是表格的宽松类型：在这里收窄
const asProc = (row: unknown) => row as NginxProcRow

const procRole = (row: NginxProcRow) =>
  row.role === 'master' ? t('monitor.nginx.roleMaster') : t('monitor.nginx.roleWorker')
</script>

<template>
  <div class="ngx">
    <div class="ngx__head">
      <span class="ngx__auto">{{ t('monitor.nginx.autoNote') }}</span>
      <el-button :loading="state.loading" @click="state.load()">{{
        t('common.refresh')
      }}</el-button>
    </div>

    <!-- 请求失败：提示 + 重试 -->
    <div v-if="state.error" class="ngx__error" role="alert">
      <el-alert type="error" show-icon :closable="false" :title="state.error" />
      <el-button type="primary" plain @click="state.load()">{{ t('common.retry') }}</el-button>
    </div>

    <el-skeleton v-if="state.loading && !state.hasData" :rows="9" animated />

    <template v-else>
      <!-- 配置漂移 / Agent 不可达警示 -->
      <el-alert
        v-if="state.data?.drifted"
        type="warning"
        show-icon
        :closable="false"
        :title="t('monitor.nginx.driftBanner')"
        class="ngx__banner"
      />
      <el-alert
        v-if="state.runState === 'unknown'"
        type="warning"
        show-icon
        :closable="false"
        :title="t('monitor.nginx.noAgent')"
        class="ngx__banner"
      />

      <!-- 四张状态卡 -->
      <div class="ngx__stats">
        <div
          class="ngx__stat"
          :class="`tone--${state.runState === 'running' ? 'green' : state.runState === 'stopped' ? 'rose' : 'amber'}`"
        >
          <i>{{ t('monitor.nginx.cardRun') }}</i>
          <b>{{ runLabel }}</b>
          <el-tooltip
            :content="
              state.data?.master_pid !== null && state.data?.master_pid !== undefined
                ? t('monitor.nginx.masterNote', {pid: state.data.master_pid})
                : t('monitor.nginx.masterNoteUnknown')
            "
            placement="top"
            :show-after="200"
          >
            <span class="ngx__note">{{
              state.data?.master_pid !== null && state.data?.master_pid !== undefined
                ? t('monitor.nginx.masterNote', {pid: state.data.master_pid})
                : t('monitor.nginx.masterNoteUnknown')
            }}</span>
          </el-tooltip>
        </div>
        <div class="ngx__stat tone--indigo">
          <i>{{ t('monitor.nginx.cardVersion') }}</i>
          <b class="ngx__stat-text">{{
            state.data?.version
              ? t('monitor.nginx.versionValue', {version: state.data.version})
              : '—'
          }}</b>
          <el-tooltip
            :content="
              state.data?.started_at
                ? t('monitor.nginx.startedNote', {time: formatDateTime(state.data.started_at)})
                : '—'
            "
            placement="top"
            :show-after="200"
          >
            <span class="ngx__note">{{
              state.data?.started_at
                ? t('monitor.nginx.startedNote', {time: formatDateTime(state.data.started_at)})
                : '—'
            }}</span>
          </el-tooltip>
        </div>
        <div class="ngx__stat tone--amber">
          <i>{{ t('monitor.nginx.cardReload') }}</i>
          <b class="ngx__stat-text">{{
            formatDateTime(state.data?.last_reload_at) || t('common.time.never')
          }}</b>
          <el-tooltip
            :content="`${t('dashboard.nginx.lastPublish')}: ${formatDateTime(state.data?.published_at) || '—'}`"
            placement="top"
            :show-after="200"
          >
            <span class="ngx__note"
              >{{ t('dashboard.nginx.lastPublish') }}:
              {{ formatDateTime(state.data?.published_at) || '—' }}</span
            >
          </el-tooltip>
        </div>
        <div class="ngx__stat tone--cyan">
          <i>{{ t('monitor.nginx.cardFragment') }}</i>
          <b>{{
            state.data?.current_version !== null && state.data?.current_version !== undefined
              ? t('common.version', {version: state.data.current_version})
              : t('component.nginxCard.noVersion')
          }}</b>
          <el-tooltip
            :content="t('monitor.nginx.fragmentNote', {hash: state.data?.current_hash ?? '—'})"
            placement="top"
            :show-after="200"
          >
            <span class="ngx__note u-mono">{{
              t('monitor.nginx.fragmentNote', {hash: state.data?.current_hash ?? '—'})
            }}</span>
          </el-tooltip>
        </div>
      </div>

      <!-- 进程 -->
      <section class="ngx__card">
        <div class="ngx__card-head">
          <b>{{ t('monitor.nginx.sectionProcess') }}</b>
          <i class="ngx__hint">{{ t('monitor.nginx.processNote') }}</i>
        </div>
        <el-table :data="state.procRows" :empty-text="t('monitor.nginx.noAgent')">
          <el-table-column :label="t('monitor.nginx.colRole')" width="120">
            <template #default="{row}">
              <span class="ngx__role" :class="`ngx__role--${asProc(row).role}`">{{
                procRole(asProc(row))
              }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.nginx.colPid')" width="120">
            <template #default="{row}">
              <span class="u-mono">{{ row.pid ?? '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.nginx.colCount')" width="120">
            <template #default="{row}">{{ row.count }}</template>
          </el-table-column>
          <el-table-column :label="t('monitor.nginx.colStarted')">
            <template #default="{row}">
              <span class="u-mono">{{ formatDateTime(row.startedAt, true) || '—' }}</span>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <!-- 片段文件 -->
      <section class="ngx__card">
        <div class="ngx__card-head">
          <b>{{ t('monitor.nginx.sectionFragment') }}</b>
          <span class="ngx__head-tags">
            <span v-if="state.data?.pending_changes" class="ngx__pending">
              {{ t('dashboard.pendingChanges', {n: state.data.pending_changes}) }}
            </span>
            <!-- 原型的“与线上一致”标签 -->
            <span class="ngx__live" :class="{'ngx__live--bad': state.data?.drifted}">
              {{
                state.data?.drifted ? t('monitor.nginx.fragLiveBad') : t('monitor.nginx.fragLiveOk')
              }}
            </span>
          </span>
        </div>
        <dl class="ngx__kv ngx__kv--cols">
          <dt>{{ t('monitor.nginx.fragPath') }}</dt>
          <el-tooltip
            :content="state.data?.agent?.fragment_path || '—'"
            :disabled="!state.data?.agent?.fragment_path"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono">{{ state.data?.agent?.fragment_path || '—' }}</dd>
          </el-tooltip>
          <dt>{{ t('dashboard.nginx.currentVersion') }}</dt>
          <dd>
            {{
              state.data?.current_version !== null && state.data?.current_version !== undefined
                ? t('common.version', {version: state.data.current_version})
                : '—'
            }}
          </dd>
          <dt>{{ t('monitor.nginx.fragHash') }}</dt>
          <el-tooltip
            :content="state.data?.current_hash || '—'"
            :disabled="!state.data?.current_hash"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono ngx__hash">{{ state.data?.current_hash || '—' }}</dd>
          </el-tooltip>
          <dt>{{ t('monitor.nginx.fragWritten') }}</dt>
          <dd class="u-mono">
            {{ formatDateTime(state.data?.fragment_modified_at, true) || '—' }}
          </dd>
          <dt>{{ t('monitor.nginx.fragDrift') }}</dt>
          <dd class="ngx__drift-text" :class="{'ngx__drift-text--bad': state.data?.drifted}">
            {{
              state.data?.drifted ? t('monitor.nginx.fragDriftBad') : t('monitor.nginx.fragDriftOk')
            }}
          </dd>
        </dl>
      </section>

      <!-- 错误日志尾部：没有 nginx:log:view 权限时不渲染这一段 -->
      <LogViewer
        v-if="state.canViewLog"
        class="ngx__log"
        :content="state.logText"
        :loading="state.logLoading"
        :lines="state.logLines"
        max-height="320px"
        @update:lines="state.logLines = $event"
        @reload="state.loadLog()"
      />

      <!-- Agent 信息（只读）：原型之外保留的增强面板，放到页尾 -->
      <section class="ngx__card">
        <div class="ngx__card-head">
          <b>{{ t('monitor.nginx.sectionAgent') }}</b>
        </div>
        <dl class="ngx__kv ngx__kv--cols">
          <dt>{{ t('monitor.nginx.agentBin') }}</dt>
          <el-tooltip
            :content="state.data?.agent?.nginx_bin || '—'"
            :disabled="!state.data?.agent?.nginx_bin"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono">{{ state.data?.agent?.nginx_bin || '—' }}</dd>
          </el-tooltip>
          <dt>{{ t('monitor.nginx.agentEtc') }}</dt>
          <el-tooltip
            :content="state.data?.agent?.nginx_etc || '—'"
            :disabled="!state.data?.agent?.nginx_etc"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono">{{ state.data?.agent?.nginx_etc || '—' }}</dd>
          </el-tooltip>
          <dt>{{ t('monitor.nginx.agentPid') }}</dt>
          <el-tooltip
            :content="state.data?.agent?.pid_file || '—'"
            :disabled="!state.data?.agent?.pid_file"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono">{{ state.data?.agent?.pid_file || '—' }}</dd>
          </el-tooltip>
          <dt>{{ t('monitor.nginx.agentErrorLog') }}</dt>
          <el-tooltip
            :content="state.data?.agent?.error_log || '—'"
            :disabled="!state.data?.agent?.error_log"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono">{{ state.data?.agent?.error_log || '—' }}</dd>
          </el-tooltip>
          <dt>{{ t('monitor.nginx.allowlist') }}</dt>
          <el-tooltip
            :content="state.data?.agent?.upstream_allowlist.join('、') || '—'"
            :disabled="(state.data?.agent?.upstream_allowlist.length ?? 0) === 0"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono">{{ state.data?.agent?.upstream_allowlist.join('、') || '—' }}</dd>
          </el-tooltip>
          <dt>{{ t('monitor.nginx.domainAllowlist') }}</dt>
          <el-tooltip
            :content="state.data?.agent?.upstream_domain_allowlist.join('、') || '—'"
            :disabled="(state.data?.agent?.upstream_domain_allowlist.length ?? 0) === 0"
            placement="top"
            :show-after="200"
          >
            <dd class="u-mono">
              {{ state.data?.agent?.upstream_domain_allowlist.join('、') || '—' }}
            </dd>
          </el-tooltip>
        </dl>
      </section>
    </template>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/breakpoints' as *;
@use '../../../../styles/mixins' as *;

.ngx {
  @include page;
}

.ngx__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;
}

.ngx__auto {
  font-size: 12.5px;
  color: var(--u-text-3);
}

.ngx__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;

  .el-alert {
    border-radius: 12px;
  }
}

.ngx__banner {
  border-radius: 12px;
}

.ngx__stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;

  @include tablet-down {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.ngx__stat {
  display: grid;
  gap: 3px;
  min-width: 0;
  padding: 14px;
  border: 1px solid #e8eaf6;
  border-radius: 14px;
  background: radial-gradient(150% 100% at 100% 0%, var(--u-tone-soft) 0%, #fff 60%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -22px var(--u-tone-glow);

  i {
    font-size: 12px;
    font-style: normal;
    color: var(--u-text-3);
  }

  b {
    font-size: 22px;
    line-height: 1.2;
    font-weight: 800;
    letter-spacing: -0.4px;
    font-variant-numeric: tabular-nums;
  }
}

.ngx__stat-text {
  font-size: 17px !important;
  line-height: 1.35 !important;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ngx__note {
  overflow: hidden;
  font-size: 11.5px;
  line-height: 1.35;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.ngx__card {
  @include card;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  padding: 14px 16px;
}

.ngx__card-head {
  @include card-head;

  > b {
    font-weight: 700;
  }
}

.ngx__hint {
  font-size: 12px;
  font-style: normal;
  font-weight: 500;
  color: var(--u-text-3);
}

.ngx__head-tags {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 8px;
}

.ngx__pending {
  padding: 2px 10px;
  border: 1px solid #fbe3ad;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 650;
  color: #b45309;
  background: #fff7e0;
}

// 片段文件卡片头部的“与线上一致”标签（对齐原型）
.ngx__live {
  padding: 2px 10px;
  border: 1px solid #bbe7c9;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 650;
  color: #15803d;
  background: #eaf9f0;

  &--bad {
    border-color: #f4bebe;
    color: #be123c;
    background: #fff1f2;
  }
}

.ngx__role {
  padding: 0 9px;
  border: 1px solid #c3caff;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 600;
  line-height: 22px;
  color: #4338ca;
  background: #eef0ff;

  &--worker {
    border-color: #d6dde8;
    color: #475569;
    background: #f1f5f9;
  }
}

.ngx__kv {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 8px 16px;
  margin: 0;
  padding: 12px 14px;
  border: 1px solid #eceefa;
  border-radius: 12px;
  background: #f8f9ff;

  dt {
    font-size: 13px;
    color: var(--u-text-3);
    white-space: nowrap;
  }

  dd {
    min-width: 0;
    margin: 0;
    overflow: hidden;
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  // 卡片通栏后两列排布，接近原型的信息密度
  &--cols {
    @media (width >= 1024px) {
      grid-template-columns: max-content minmax(0, 1fr) max-content minmax(0, 1fr);
      align-items: center;
    }
  }
}

.ngx__hash {
  font-weight: 500;
}

// 漂移行文字
.ngx__drift-text {
  color: #15803d;

  &--bad {
    color: #be123c;
  }
}

.ngx__log {
  @include card;

  padding: 12px 16px;
}
</style>
