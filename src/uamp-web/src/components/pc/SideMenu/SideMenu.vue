<!-- 左侧导航菜单（Element Plus）：由路由表按当前管理员的权限点生成，与路由守卫用同一份权限数据。
     每个一级菜单一种图标色，当前项用品牌色突出；平板与小窗口收成一列图标。只有一个页面的一级菜单直接显示成一个菜单项。 -->
<script setup lang="ts">
import {computed, type Component} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {useI18n} from 'vue-i18n'
import {Connection, DataLine, Grid, Key, Odometer, Setting} from '@element-plus/icons-vue'
import {useAdminMenu} from '@/admin/composables/useAdminMenu'
import type {MenuIcon} from '@/types/router'
import {MENU_TONE} from '@/utils/menu'

/** 一级菜单的图标 */
const ICONS: Record<MenuIcon, Component> = {
  dashboard: Odometer,
  app: Grid,
  auth: Key,
  proxy: Connection,
  monitor: DataLine,
  system: Setting,
}

withDefaults(
  defineProps<{
    /** 收成一列图标（平板与小窗口） */
    collapsed?: boolean
  }>(),
  {collapsed: false},
)

const {t} = useI18n()
const route = useRoute()
const router = useRouter()
const menu = useAdminMenu()

const activePath = computed(() => route.path)

function go(path: string) {
  void router.push(path)
}

function toneClass(icon: MenuIcon): string {
  return `tone--${MENU_TONE[icon]}`
}
</script>

<template>
  <el-menu
    class="side-menu"
    :class="{'side-menu--collapsed': collapsed}"
    :collapse="collapsed"
    :collapse-transition="false"
    :default-active="activePath"
    @select="go"
  >
    <template v-for="group in menu" :key="group.key">
      <el-menu-item v-if="group.items.length === 1" :index="group.items[0]?.path ?? '/'">
        <span class="side-menu__ico" :class="toneClass(group.icon)">
          <el-icon><component :is="ICONS[group.icon]" /></el-icon>
        </span>
        <template #title>{{ t(group.title) }}</template>
      </el-menu-item>
      <el-sub-menu v-else :index="`group-${group.key}`">
        <template #title>
          <span class="side-menu__ico" :class="toneClass(group.icon)">
            <el-icon><component :is="ICONS[group.icon]" /></el-icon>
          </span>
          <span>{{ t(group.title) }}</span>
        </template>
        <el-menu-item v-for="item in group.items" :key="item.key" :index="item.path">
          {{ t(item.title) }}
        </el-menu-item>
      </el-sub-menu>
    </template>
  </el-menu>
</template>

<style scoped lang="scss">
.side-menu {
  --el-menu-bg-color: transparent;
  --el-menu-text-color: var(--u-text-2);
  --el-menu-hover-bg-color: rgb(91 108 255 / 9%);
  --el-menu-hover-text-color: var(--u-primary);
  --el-menu-active-color: #fff;
  --el-menu-border-color: transparent;
  --el-menu-item-height: 42px;
  --el-menu-sub-item-height: 36px;
  --el-menu-base-level-padding: 12px;

  width: 100%;
  min-height: 0;
  padding: 4px 0;
  overflow: hidden auto;
  border-right: 0;

  &:not(.el-menu--collapse) {
    :deep(.el-menu-item),
    :deep(.el-sub-menu__title) {
      margin: 2px 0;
      border-radius: 10px;
    }
  }

  :deep(.el-sub-menu__title) {
    font-weight: 600;
  }

  // 当前项：品牌色渐变底
  :deep(.el-menu-item.is-active) {
    color: #fff;
    font-weight: 650;
    background: linear-gradient(135deg, #5b6cff 0%, #8b5cf6 100%);
    box-shadow: 0 10px 20px -10px rgb(91 108 255 / 90%);

    &:hover {
      background: linear-gradient(135deg, #6373ff 0%, #9669ff 100%);
    }

    .side-menu__ico {
      color: #fff;
      background: rgb(255 255 255 / 24%);
      box-shadow: none;
    }
  }

  :deep(.el-sub-menu.is-active > .el-sub-menu__title) {
    color: var(--u-primary);
  }

  &.el-menu--collapse {
    width: 100%;
    padding: 0;

    :deep(.el-menu-item),
    :deep(.el-sub-menu > .el-sub-menu__title) {
      margin: 4px 0;
      border-radius: 10px;
    }

    .side-menu__ico {
      margin-right: 0;
    }
  }
}

.side-menu__ico {
  display: inline-grid;
  place-content: center;
  width: 26px;
  height: 26px;
  margin-right: 8px;
  border-radius: 8px;
  font-size: 16px;
  vertical-align: middle;
  color: var(--u-tone-text);
  background: var(--u-tone-soft);
  transition:
    background 0.15s,
    color 0.15s;

  // Element Plus 的菜单规则会给菜单里的图标加 width:24px / margin-right:5px /
  // font-size:18px（.el-menu-item [class^="el-icon"]），把 26px 色块里的图标
  // 挤得偏左又上下不居中（体验问题 3）。这里重置回色块的排版：图标盒随色块
  // 的 Grid 居中，字号跟色块一致。
  :deep(.el-icon) {
    width: 1em;
    height: 1em;
    margin-right: 0;
    font-size: inherit;
    vertical-align: middle;
  }
}

// 悬停时图标块变成实底
@media (hover: hover) {
  .side-menu :deep(.el-menu-item:hover .side-menu__ico),
  .side-menu :deep(.el-sub-menu__title:hover .side-menu__ico) {
    color: #fff;
    background: var(--u-tone);
  }
}
</style>
