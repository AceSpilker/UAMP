<!-- 变更清单（PC）：新增 / 修改（含字段）/ 移除，底部按冲突与连通性预检给出结论 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {statusProps} from '@/utils/dict'
import type {Change, Conflict, PrecheckItem} from '@/types'

const props = defineProps<{
  changes: Change[]
  conflicts: Conflict[]
  precheck: PrecheckItem[]
}>()
const {t} = useI18n()

/** 修改类变更的逐字段说明：字段名: 旧值 → 新值 */
function fieldSummary(change: Change): string {
  return (change.fields ?? [])
    .map((f) => `${f.name}: ${String(f.old)} → ${String(f.new)}`)
    .join(' · ')
}

const badTargets = (): number => props.precheck.filter((p) => !p.reachable).length
</script>

<template>
  <div class="chg-pc">
    <p v-if="changes.length === 0" class="u-muted">{{ t('proxy.nginx.changeNone') }}</p>
    <ul v-else class="chg-pc__list">
      <li v-for="(c, i) in changes" :key="i" class="chg-pc__item">
        <StatusTag v-bind="statusProps('change', c.type)" />
        <span class="u-mono">{{ c.access_path }}</span>
        <span class="chg-pc__desc">
          {{ c.app_code }}<template v-if="fieldSummary(c)"> · {{ fieldSummary(c) }}</template>
        </span>
      </li>
    </ul>

    <div
      class="chg-pc__foot"
      :class="conflicts.length > 0 ? 'is-bad' : badTargets() > 0 ? 'is-warn' : 'is-ok'"
    >
      <template v-if="conflicts.length > 0">
        <span>{{ t('proxy.nginx.conflictBlock') }}</span>
        <span v-for="(c, i) in conflicts" :key="i" class="chg-pc__conflict">
          <span class="u-mono">{{ c.access_path }}</span> · {{ c.message }}
        </span>
      </template>
      <span v-else-if="badTargets() > 0">
        {{ t('proxy.nginx.precheckBadCount', {n: badTargets()}) }}
      </span>
      <span v-else>{{ t('proxy.nginx.allClear') }}</span>
    </div>
  </div>
</template>

<style scoped lang="scss">
.chg-pc {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 10px;
}

.chg-pc__list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  margin: 0;
  padding: 0;
  overflow: auto;
  list-style: none;
}

.chg-pc__item {
  display: grid;
  grid-template-columns: max-content max-content minmax(0, 1fr);
  align-items: center;
  gap: 6px 8px;
  padding: 7px 10px;
  border: 1px solid #eef0f8;
  border-radius: 10px;
  background: #fafbff;
  font-size: 12.5px;
}

.chg-pc__desc {
  min-width: 0;
  overflow: hidden;
  color: var(--u-text-2);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.chg-pc__foot {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  padding: 8px 12px;
  border-radius: 10px;
  font-size: 12.5px;

  &.is-ok {
    color: #15803d;
    background: #edfaf1;
  }

  &.is-warn {
    color: #b45309;
    background: #fff7e0;
  }

  &.is-bad {
    color: #be123c;
    background: #fff1f2;
  }
}

.chg-pc__conflict {
  font-size: 12px;
  overflow-wrap: anywhere;
}
</style>
