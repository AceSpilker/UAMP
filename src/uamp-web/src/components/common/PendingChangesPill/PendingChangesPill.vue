<!-- "待发布变更"提醒：有未发布的规则变更时显示，点击进入 Nginx 配置管理页。
     后台顶栏与手机导航弹层各放一个。入口只链到当前管理员能进的页面，没有权限时只提示、不带链接。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {RouterLink} from 'vue-router'
import {useAdminAppStore} from '@/admin/stores/app'
import {useUserStore} from '@/admin/stores/user'

const emit = defineEmits<{
  /** 点击了提醒（手机上导航弹层据此收起） */
  select: []
}>()

const {t, n} = useI18n()
const app = useAdminAppStore()
const user = useUserStore()

const count = computed(() => app.pendingChanges)
const label = computed(() => t('component.pendingPill', {n: n(count.value)}))
const to = computed<string | null>(() => {
  if (count.value <= 0) return null
  if (user.hasPermission('nginx:config:view')) return '/admin/proxy/nginx'
  if (user.hasPermission('monitor:nginx:view')) return '/admin/monitor/nginx'
  return null
})
</script>

<template>
  <component
    :is="to ? RouterLink : 'span'"
    v-if="count > 0"
    :to="to ?? undefined"
    class="pending-pill"
    @click="emit('select')"
  >
    <svg class="pending-pill__icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
      <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="1.6" />
      <path
        d="M8 4.8V8l2.2 1.6"
        fill="none"
        stroke="currentColor"
        stroke-width="1.6"
        stroke-linecap="round"
      />
    </svg>
    <span>{{ label }}</span>
  </component>
</template>

<style scoped lang="scss">
.pending-pill {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 5px;
  padding: 3px 10px 3px 8px;
  border: 1px solid #fbd38d;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 650;
  color: #b45309;
  text-decoration: none;
  background: linear-gradient(135deg, #fff7e0, #ffe9c2);
  box-shadow: 0 6px 14px -10px rgb(245 158 11 / 90%);
}

a.pending-pill {
  cursor: pointer;
}

.pending-pill__icon {
  display: block;
}

@media (hover: hover) {
  a.pending-pill:hover {
    color: #92400e;
    box-shadow: 0 8px 16px -8px rgb(245 158 11 / 95%);
  }
}
</style>
