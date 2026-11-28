<!-- 冲突详情的内容区（PC）：放在 el-popover 里。加载中 / 无冲突 / 目标不在网段 / 冲突列表四种状态 -->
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
  <div class="conflict-pc">
    <p class="conflict-pc__path u-mono">{{ s.conflictPath }}</p>
    <p v-if="s.conflictLoading" class="u-muted">{{ t('proxy.rule.checking') }}</p>
    <template v-else>
      <p v-if="s.conflictBlocked" class="conflict-pc__bad">
        {{ s.conflictBlockedMessage || t('proxy.rule.targetBlocked') }}
      </p>
      <p v-if="s.conflicts.length === 0" class="u-muted">{{ t('proxy.rule.conflictEmpty') }}</p>
      <ul v-else class="conflict-pc__list">
        <li v-for="(c, i) in s.conflicts" :key="i" class="conflict-pc__item">
          <StatusTag v-bind="statusProps('conflict', c.type)" />
          <span class="u-mono">{{ c.access_path }}</span>
          <el-tooltip :content="c.message" placement="top" :show-after="200">
            <span class="conflict-pc__msg">{{ c.message }}</span>
          </el-tooltip>
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped lang="scss">
.conflict-pc {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}

.conflict-pc__path {
  margin: 0;
  font-weight: 700;
}

.conflict-pc__bad {
  margin: 0;
  font-size: 12.5px;
  color: #be123c;
}

.conflict-pc__list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  max-height: 220px;
  margin: 0;
  padding: 0;
  overflow: auto;
  overscroll-behavior: contain;
  list-style: none;
}

.conflict-pc__item {
  display: grid;
  grid-template-columns: max-content max-content minmax(0, 1fr);
  align-items: center;
  gap: 6px 8px;
  padding: 6px 8px;
  border: 1px solid #f4d4d4;
  border-radius: 10px;
  background: #fff5f5;
  font-size: 12.5px;
}

.conflict-pc__msg {
  min-width: 0;
  overflow: hidden;
  color: var(--u-text-2);
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
