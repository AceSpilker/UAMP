<!-- 后台导航菜单（手机）：分组列表，渲染在外壳的导航弹层里。由路由表按当前管理员的权限点生成，与 PC 端用的是同一份。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useRoute} from 'vue-router'
import {useI18n} from 'vue-i18n'
import {useAdminMenu} from '@/admin/composables/useAdminMenu'
import {MENU_TONE, MENU_VANT_ICON} from '@/utils/menu'

const emit = defineEmits<{
  /** 点了某个页面：外壳据此收起弹层并跳转 */
  select: [path: string]
}>()

const {t} = useI18n()
const route = useRoute()
const menu = useAdminMenu()
const activePath = computed(() => route.path)
</script>

<template>
  <nav class="side-menu" :aria-label="t('common.adminMenu')">
    <section
      v-for="group in menu"
      :key="group.key"
      class="side-menu__group"
      :class="`tone--${MENU_TONE[group.icon]}`"
    >
      <div class="side-menu__head">
        <van-icon class="side-menu__ico" :name="MENU_VANT_ICON[group.icon]" />
        <span>{{ t(group.title) }}</span>
      </div>
      <button
        v-for="item in group.items"
        :key="item.key"
        type="button"
        class="side-menu__link"
        :class="{'side-menu__link--on': item.path === activePath}"
        :aria-current="item.path === activePath ? 'page' : undefined"
        @click="emit('select', item.path)"
      >
        {{ t(item.title) }}
      </button>
    </section>
  </nav>
</template>

<style scoped lang="scss">
.side-menu {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;

  &__group {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 2px;
    padding: 2px 0 8px;
  }

  &__head {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: center;
    gap: 8px;
    padding: 8px 8px 4px;
    font-size: 12.5px;
    font-weight: 700;
    color: var(--u-text-3);
  }

  &__ico {
    display: inline-grid;
    place-content: center;
    width: 30px;
    height: 30px;
    border-radius: 9px;
    font-size: 15px;
    color: var(--u-tone-text);
    background: var(--u-tone-soft);
  }

  &__link {
    appearance: none;
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    width: 100%;
    min-height: 44px; // 触控目标不小于 44px
    padding: 11px 10px 11px 32px;
    border: 0;
    border-radius: 12px;
    font: inherit;
    font-size: 14.5px;
    text-align: left;
    color: var(--u-text-2);
    background: none;
    cursor: pointer;
  }
}

@media (hover: hover) {
  .side-menu__link:hover {
    background: rgb(91 108 255 / 8%);
  }
}

.side-menu__link--on,
.side-menu__link--on:hover {
  color: #fff;
  font-weight: 700;
  background: linear-gradient(135deg, #5b6cff, #8b5cf6);
  box-shadow: 0 8px 18px -10px rgb(91 108 255 / 85%);
}
</style>
