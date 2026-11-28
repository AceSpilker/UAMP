<!-- 通知入口（后台顶栏）：铃铛 + 未读数角标，点开是通知列表（待发布变更、配置漂移、Agent 不可达、异常应用、即将过期的授权码）。
     点某一条进入对应的页面；没有权限的条目只做提示、不带链接。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useRouter} from 'vue-router'
import {useI18n} from 'vue-i18n'
import {Bell} from '@element-plus/icons-vue'
import {useAdminAppStore} from '@/admin/stores/app'

const {t} = useI18n()
const router = useRouter()
const app = useAdminAppStore()

const items = computed(() =>
  app.notices.map((notice) => ({...notice, text: t(notice.key, notice.params ?? {})})),
)
const count = computed(() => items.value.length)

function go(to: string) {
  if (to) void router.push(to)
}
</script>

<template>
  <el-dropdown
    class="notice-bell"
    trigger="click"
    placement="bottom-end"
    :popper-options="{strategy: 'fixed'}"
    @command="go"
  >
    <button type="button" class="notice-bell__btn" :aria-label="t('common.notification')">
      <el-badge :value="count" :hidden="count === 0" :max="99">
        <el-icon :size="18"><Bell /></el-icon>
      </el-badge>
    </button>
    <template #dropdown>
      <el-dropdown-menu class="notice-bell__menu">
        <el-dropdown-item v-if="count === 0" disabled>{{
          t('component.notice.empty')
        }}</el-dropdown-item>
        <el-dropdown-item
          v-for="item in items"
          :key="item.id"
          :command="item.to ?? ''"
          :disabled="!item.to"
        >
          <span
            class="notice-bell__dot"
            :class="`notice-bell__dot--${item.level}`"
            aria-hidden="true"
          ></span>
          <span class="notice-bell__text">{{ item.text }}</span>
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<style scoped lang="scss">
.notice-bell__btn {
  display: inline-grid;
  place-content: center;
  width: 36px;
  height: 36px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  color: var(--u-text-2);
  background: transparent;
  cursor: pointer;

  &:focus-visible {
    outline: 2px solid var(--u-primary);
    outline-offset: 2px;
  }
}

.notice-bell__menu {
  min-width: 260px;
}

:deep(.notice-bell__menu .el-dropdown-menu__item) {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center; // 圆点与消息文本垂直居中（单行与两行都居中）
  gap: 8px;
  line-height: 1.5;
}

.notice-bell__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--u-info);

  &--error {
    background: var(--u-danger);
  }

  &--warning {
    background: var(--u-warning);
  }
}

.notice-bell__text {
  min-width: 0;
}
</style>
