<!-- 应用选择（手机，复选列表）：按分组列出应用，整行可点。结果与应用 id 数组，与 PC 端的 AppTreeSelect 是同一份值。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import type {AppTreeGroup} from '@/utils/appTree'
import {buildAppTree} from '@/utils/appTree'

const props = withDefaults(
  defineProps<{
    modelValue: number[]
    groups: AppTreeGroup[]
    /** 显示搜索框，按名称过滤 */
    searchable?: boolean
    disabled?: boolean
  }>(),
  {searchable: true, disabled: false},
)
const emit = defineEmits<{
  'update:modelValue': [ids: number[]]
}>()

const {t} = useI18n()
const keyword = ref('')
const tree = computed(() => buildAppTree(props.groups))

/** 按关键字过滤分组与应用；空的分组不显示 */
const shown = computed(() => {
  const word = keyword.value.trim().toLowerCase()
  return tree.value
    .map((group) => {
      const apps = (group.apps ?? []).filter(
        (app) => !word || app.name.toLowerCase().includes(word),
      )
      return {...group, apps}
    })
    .filter((group) => group.apps.length > 0)
})
</script>

<template>
  <div class="app-picker">
    <van-search
      v-if="searchable"
      v-model="keyword"
      shape="round"
      class="app-picker__search"
      :placeholder="t('component.appPicker.searchPlaceholder')"
    />
    <van-checkbox-group
      :model-value="modelValue"
      :disabled="disabled"
      @update:model-value="emit('update:modelValue', $event)"
    >
      <section v-for="group in shown" :key="group.id" class="app-picker__group">
        <p class="app-picker__title">{{ group.name }}</p>
        <div class="app-picker__list">
          <van-checkbox
            v-for="app in group.apps"
            :key="app.id"
            :name="app.id"
            class="app-picker__row"
          >
            <span class="app-picker__text">
              <b class="app-picker__name">{{ app.name }}</b>
              <i v-if="app.disabled" class="app-picker__note">{{
                t('component.appPicker.disabled')
              }}</i>
            </span>
          </van-checkbox>
        </div>
      </section>
    </van-checkbox-group>
    <van-empty v-if="shown.length === 0" :description="t('component.appPicker.empty')" />
  </div>
</template>

<style scoped lang="scss">
.app-picker {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  min-width: 0;

  &__search {
    padding: 0 0 4px;
    background: none;

    :deep(.van-search__content) {
      // 触控目标不小于 40px（Vant 默认 34px）
      min-height: 40px;
    }

    :deep(.van-field__control) {
      // 手机硬规则：输入框字号不小于 16px，iOS 聚焦才不会自动放大页面
      font-size: 16px;
    }
  }

  &__title {
    margin: 0 0 4px;
    padding: 0 4px;
    font-size: 12.5px;
    font-weight: 700;
    color: var(--u-text-3);
  }

  &__list {
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: #fff;
  }

  &__row {
    min-height: 48px; // 整行可点，触控目标不小于 44px
    padding: 6px 14px;
    border-top: 1px solid #f1f2f8;

    &:first-child {
      border-top: 0;
    }
  }

  &__text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;
  }

  &__name {
    overflow: hidden;
    font-size: 14.5px;
    font-weight: 600;
    text-overflow: ellipsis;
  }

  &__note {
    font-size: 12px;
    font-style: normal;
    color: var(--u-text-3);
  }
}
</style>
