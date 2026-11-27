<!-- 变更清单（手机）：新增 / 修改 / 移除，底部按冲突与连通性预检给出结论 -->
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

function fieldSummary(change: Change): string {
  return (change.fields ?? [])
    .map((f) => `${f.name}: ${String(f.old)} → ${String(f.new)}`)
    .join(' · ')
}

function badTargets(): number {
  return props.precheck.filter((p) => !p.reachable).length
}
</script>

<template>
  <div class="chg-m">
    <p v-if="changes.length === 0" class="chg-m__none">{{ t('proxy.nginx.changeNone') }}</p>
    <div v-else class="chg-m__list">
      <div v-for="(c, i) in changes" :key="i" class="chg-m__item">
        <div class="chg-m__head">
          <StatusTag v-bind="statusProps('change', c.type)" />
          <span class="u-mono">{{ c.access_path }}</span>
        </div>
        <p v-if="fieldSummary(c)" class="chg-m__desc">{{ c.app_code }} · {{ fieldSummary(c) }}</p>
        <p v-else class="chg-m__desc">{{ c.app_code }}</p>
      </div>
    </div>

    <div
      class="chg-m__foot"
      :class="conflicts.length > 0 ? 'is-bad' : badTargets() > 0 ? 'is-warn' : 'is-ok'"
    >
      <template v-if="conflicts.length > 0">
        <span>{{ t('proxy.nginx.conflictBlock') }}</span>
        <span v-for="(c, i) in conflicts" :key="i" class="chg-m__conflict">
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
.chg-m {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}

.chg-m__none {
  margin: 0;
  font-size: 13px;
  color: var(--u-text-3);
}

.chg-m__list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
}

.chg-m__item {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 3px;
  padding: 8px 10px;
  border: 1px solid #eef0f8;
  border-radius: 10px;
  background: #fafbff;
}

.chg-m__head {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
}

.chg-m__desc {
  margin: 0;
  font-size: 12px;
  color: var(--u-text-2);
  overflow-wrap: anywhere;
}

.chg-m__foot {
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

.chg-m__conflict {
  font-size: 12px;
  overflow-wrap: anywhere;
}
</style>
