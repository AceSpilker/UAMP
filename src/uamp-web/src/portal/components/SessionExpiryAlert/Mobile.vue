<!-- 会话即将到期的提醒条（手机）：出现在搜索栏下方，说明"继续使用会自动续期" -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import type {SessionExpiryState} from './SessionExpiryAlert'

defineOptions({inheritAttrs: false})
defineProps<SessionExpiryState>()
const {t} = useI18n()
</script>

<template>
  <div v-if="visible" class="session-expiry" role="alert">
    <van-icon name="clock-o" class="session-expiry__icon" aria-hidden="true" />
    <span class="session-expiry__text">
      <b>{{ t('portal.session.expiringTitle') }}</b>
      <i>{{ t('portal.session.expiringText') }}</i>
    </span>
  </div>
</template>

<style scoped lang="scss">
.session-expiry {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: start;
  gap: 8px;
  margin: 10px 16px 0;
  padding: 9px 12px;
  border: 1px solid #fde68a;
  border-radius: 12px;
  font-size: 12.5px;
  line-height: 1.5;
  color: #b45309;
  background: #fffbeb;
}

.session-expiry__icon {
  margin-top: 2px;
  font-size: 16px;
}

.session-expiry__text {
  display: grid;
  min-width: 0;

  b {
    font-weight: 700;
  }

  i {
    font-style: normal;
  }
}
</style>
