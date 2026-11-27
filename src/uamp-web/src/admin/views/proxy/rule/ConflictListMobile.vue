<!-- 冲突详情的内容区（手机）：放在 DetailSheet 底部弹层里，配色与 PC 一致 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {RulePageView} from './useRulePage'

const props = defineProps<{state: RulePageView}>()
const {t} = useI18n()
const s = useViewProps(props).state
</script>

<template>
  <div class="conflict-m">
    <p class="conflict-m__path u-mono">{{ s.conflictPath }}</p>
    <p v-if="s.conflictLoading" class="conflict-m__note">{{ t('proxy.rule.checking') }}</p>
    <template v-else>
      <p v-if="s.conflictBlocked" class="conflict-m__bad">
        {{ s.conflictBlockedMessage || t('proxy.rule.targetBlocked') }}
      </p>
      <p v-if="s.conflicts.length === 0" class="conflict-m__note">
        {{ t('proxy.rule.conflictEmpty') }}
      </p>
      <div v-else class="conflict-m__list">
        <div v-for="(c, i) in s.conflicts" :key="i" class="conflict-m__item">
          <div class="conflict-m__head">
            <StatusTag v-bind="statusProps('conflict', c.type)" />
            <span class="u-mono">{{ c.access_path }}</span>
          </div>
          <p class="conflict-m__msg">{{ c.message }}</p>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped lang="scss">
.conflict-m {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
}

.conflict-m__path {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  overflow-wrap: anywhere;
}

.conflict-m__note {
  margin: 0;
  font-size: 13px;
  color: var(--u-text-3);
}

.conflict-m__bad {
  margin: 0;
  padding: 8px 12px;
  border-radius: 10px;
  font-size: 13px;
  color: #be123c;
  background: #ffe9ec;
}

.conflict-m__list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}

.conflict-m__item {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid #f4d4d4;
  border-radius: 12px;
  background: #fff5f5;
}

.conflict-m__head {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
}

.conflict-m__msg {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}
</style>
