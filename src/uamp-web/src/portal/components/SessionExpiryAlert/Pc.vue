<!-- 会话即将到期的提醒条（PC 与平板）：出现在顶栏下方，说明"继续使用会自动续期" -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import type {SessionExpiryState} from './SessionExpiryAlert'

defineOptions({inheritAttrs: false})
defineProps<SessionExpiryState>()
const {t} = useI18n()
</script>

<template>
  <el-alert
    v-if="visible"
    class="session-expiry"
    type="warning"
    show-icon
    :closable="false"
    :title="t('portal.session.expiringTitle')"
    :description="t('portal.session.expiringText')"
    role="alert"
  />
</template>

<style scoped lang="scss">
.session-expiry {
  margin: 12px 24px 0;
  border-radius: 12px;
}
</style>
