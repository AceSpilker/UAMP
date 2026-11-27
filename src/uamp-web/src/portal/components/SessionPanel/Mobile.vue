<!-- 会话信息（手机）：从底部弹出的面板，内容与 PC 相同；语言切换与退出登录放在面板里，退出按钮整行，底部留出安全区。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import LangSwitch from '@/components/mobile/LangSwitch/LangSwitch.vue'
import type {SessionPanelState} from './SessionPanel'

defineOptions({inheritAttrs: false})
const props = defineProps<SessionPanelState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <van-popup
    :show="state.open"
    position="bottom"
    round
    closeable
    class="session-panel"
    :style="{maxHeight: '90%'}"
    @update:show="!$event && state.close()"
  >
    <div class="session-panel__head">
      <span class="session-panel__avatar" aria-hidden="true">{{ state.initial }}</span>
      <div class="session-panel__text">
        <b>{{ state.name }}</b>
        <i v-if="state.codeMask" class="u-mono session-panel__mask">{{ state.codeMask }}</i>
        <i>{{ t('portal.session.online') }}</i>
      </div>
    </div>
    <div class="session-panel__body">
      <van-cell-group inset>
        <van-cell :title="t('portal.session.loggedInAt')" :value="state.loggedInAt" />
        <van-cell :title="t('portal.session.duration')" :value="state.duration" />
        <van-cell :title="t('portal.session.expiresAt')" :value="state.expiresAt" />
        <van-cell :title="t('portal.session.remaining')" :value="state.remaining" />
        <van-cell :title="t('portal.session.ip')" :value="state.ip" class="session-panel__mono" />
        <van-cell :title="t('portal.session.device')" :value="state.device" />
        <van-cell :title="t('portal.session.apps')" :value="state.apps" />
      </van-cell-group>
      <p class="session-panel__renew">
        <van-icon name="replay" aria-hidden="true" />
        <span>{{ t('portal.session.renewHint') }}</span>
      </p>
    </div>
    <div class="session-panel__foot">
      <div class="session-panel__lang">
        <span class="session-panel__lang-label">{{ t('lang.label') }}</span>
        <LangSwitch />
      </div>
      <van-button block plain type="primary" class="session-panel__back" @click="state.close()">{{
        t('portal.session.back')
      }}</van-button>
      <van-button block type="danger" class="session-panel__logout" @click="state.logout()">{{
        t('common.logout')
      }}</van-button>
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.session-panel {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  overflow: hidden;

  :deep(.van-popup__close-icon) {
    color: var(--u-text-3);
  }
}

.session-panel__head {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 12px;
  padding: 18px 44px 12px 20px;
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

.session-panel__body {
  min-height: 0;
  padding-bottom: 4px;
  overflow: auto;
  overscroll-behavior: contain;

  :deep(.van-cell__value) {
    min-width: 0;
    overflow-wrap: anywhere;
  }
}

.session-panel__mono :deep(.van-cell__value) {
  font-family: var(--u-font-mono);
}

.session-panel__renew {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: start;
  gap: 6px;
  margin: 10px 0 0;
  padding: 0 12px;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--u-success);
}

.session-panel__foot {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  padding: 12px 16px calc(14px + env(safe-area-inset-bottom));

  :deep(.van-button) {
    height: 44px;
  }
}

.session-panel__lang {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 10px;
}

.session-panel__lang-label {
  font-size: 14px;
}
</style>
