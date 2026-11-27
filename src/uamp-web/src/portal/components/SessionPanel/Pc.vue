<!-- 会话信息（PC 与平板）：右侧抽屉。授权码名称、登录时间、会话时长、到期时间、来源 IP、设备、可访问应用数；底部是续期说明与退出登录。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {Refresh} from '@element-plus/icons-vue'
import {useViewProps} from '@/composables/useViewProps'
import type {SessionPanelState} from './SessionPanel'

defineOptions({inheritAttrs: false})
const props = defineProps<SessionPanelState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <el-drawer
    :model-value="state.open"
    :title="t('portal.session.title')"
    :size="380"
    class="session-panel"
    @update:model-value="!$event && state.close()"
  >
    <div class="session-panel__body">
      <div class="session-panel__head">
        <span class="session-panel__avatar" aria-hidden="true">{{ state.initial }}</span>
        <span class="session-panel__text">
          <b>{{ state.name }}</b>
          <i v-if="state.codeMask" class="u-mono session-panel__mask">{{ state.codeMask }}</i>
          <i>{{ t('portal.session.online') }}</i>
        </span>
      </div>
      <el-descriptions :column="1" border>
        <el-descriptions-item :label="t('portal.session.loggedInAt')">{{
          state.loggedInAt
        }}</el-descriptions-item>
        <el-descriptions-item :label="t('portal.session.duration')">{{
          state.duration
        }}</el-descriptions-item>
        <el-descriptions-item :label="t('portal.session.expiresAt')">{{
          state.expiresAt
        }}</el-descriptions-item>
        <el-descriptions-item :label="t('portal.session.remaining')">{{
          state.remaining
        }}</el-descriptions-item>
        <el-descriptions-item :label="t('portal.session.ip')"
          ><span class="u-mono">{{ state.ip }}</span></el-descriptions-item
        >
        <el-descriptions-item :label="t('portal.session.device')">{{
          state.device
        }}</el-descriptions-item>
        <el-descriptions-item :label="t('portal.session.apps')">{{
          state.apps
        }}</el-descriptions-item>
      </el-descriptions>
    </div>
    <template #footer>
      <div class="session-panel__foot">
        <p class="session-panel__renew">
          <el-icon aria-hidden="true"><Refresh /></el-icon>
          <span>{{ t('portal.session.renewHint') }}</span>
        </p>
        <el-button type="danger" plain class="session-panel__logout" @click="state.logout()">
          {{ t('common.logout') }}
        </el-button>
      </div>
    </template>
  </el-drawer>
</template>

<style scoped lang="scss">
.session-panel__body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}

.session-panel__head {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 12px;
}

.session-panel__avatar {
  display: inline-grid;
  place-content: center;
  width: 42px;
  height: 42px;
  border-radius: 50%;
  font-size: 17px;
  font-weight: 800;
  color: #fff;
  background: linear-gradient(135deg, #22d3ee, #5b6cff 55%, #a855f7);
}

.session-panel__text {
  display: grid;
  min-width: 0;

  b {
    overflow: hidden;
    font-size: 15px;
    text-overflow: ellipsis;
  }

  i {
    font-size: 12.5px;
    font-style: normal;
    color: var(--u-success);
  }

  // 授权码掩码行（ABCD-****）：不是状态，用中性色
  .session-panel__mask {
    color: var(--u-text-3);
  }
}

.session-panel__foot {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
}

.session-panel__renew {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: start;
  gap: 6px;
  margin: 0;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--u-success);
}

.session-panel__logout {
  width: 100%;
}
</style>
