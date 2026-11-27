<!-- 权限点树（角色编辑用，手机）：模块上的复选框是"全选该模块"，下面按资源一行行列出权限点，父子联动。
     勾选结果是一组权限点（字符串数组），与 PC 端的 PermissionTree 是同一份值。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import type {PermissionCatalog, PermissionModule, PermissionResource} from '@/types'

const props = withDefaults(
  defineProps<{
    modelValue: string[]
    catalog: PermissionCatalog | null
    disabled?: boolean
  }>(),
  {disabled: false},
)
const emit = defineEmits<{
  'update:modelValue': [codes: string[]]
}>()

const {t} = useI18n()
const modules = computed(() => props.catalog?.modules ?? [])
const selected = computed(() => new Set(props.modelValue))

function codesOfResource(res: PermissionResource): string[] {
  return res.actions.map((action) => action.code)
}

function codesOfModule(mod: PermissionModule): string[] {
  return mod.resources.flatMap(codesOfResource)
}

/** 模块里已勾选的权限点个数 */
function countOf(mod: PermissionModule): number {
  return codesOfModule(mod).filter((code) => selected.value.has(code)).length
}

function moduleChecked(mod: PermissionModule): boolean {
  const codes = codesOfModule(mod)
  return codes.length > 0 && countOf(mod) === codes.length
}

function moduleIndeterminate(mod: PermissionModule): boolean {
  const count = countOf(mod)
  return count > 0 && count < codesOfModule(mod).length
}

/** 勾掉或取消勾选整个模块 */
function toggleModule(mod: PermissionModule, checked: boolean) {
  const codes = new Set(codesOfModule(mod))
  const next = checked
    ? [...new Set([...props.modelValue, ...codes])]
    : props.modelValue.filter((code) => !codes.has(code))
  emit('update:modelValue', next)
}
</script>

<template>
  <div class="permission-tree">
    <p v-if="modules.length === 0" class="permission-tree__empty">
      {{ t('component.permission.empty') }}
    </p>
    <section v-for="mod in modules" v-else :key="mod.module" class="permission-tree__module">
      <div class="permission-tree__head">
        <van-checkbox
          :model-value="moduleChecked(mod)"
          :indeterminate="moduleIndeterminate(mod)"
          :disabled="disabled"
          :aria-label="t('component.permission.selectAll', {name: mod.label})"
          @update:model-value="toggleModule(mod, $event)"
        >
          <b>{{ mod.label }}</b>
        </van-checkbox>
      </div>
      <div v-for="res in mod.resources" :key="res.resource" class="permission-tree__row">
        <i class="permission-tree__name">{{ res.label }}</i>
        <van-checkbox-group
          :model-value="modelValue"
          :disabled="disabled"
          class="permission-tree__points"
          @update:model-value="emit('update:modelValue', $event)"
        >
          <van-checkbox
            v-for="action in res.actions"
            :key="action.code"
            :name="action.code"
            shape="square"
          >
            {{ action.label }}
          </van-checkbox>
        </van-checkbox-group>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
.permission-tree {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  width: 100%;
  padding: 4px 0;

  &__empty {
    margin: 0;
    padding: 16px;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
    border: 1px dashed var(--u-border);
    border-radius: 12px;
  }

  &__module {
    padding: 10px 12px 12px;
    border: 1px solid #eceefa;
    border-radius: 12px;
    background: #f8f9ff;
  }

  &__head {
    padding-bottom: 6px;
  }

  &__row {
    display: grid;
    grid-template-columns: 84px minmax(0, 1fr);
    align-items: start;
    gap: 6px;
    padding: 3px 0;
  }

  &__name {
    font-size: 12.5px;
    font-style: normal;
    line-height: 40px; // 与复选框等高，文字垂直居中
    color: var(--u-text-3);
  }

  &__points {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(104px, 1fr));
    gap: 2px 6px;
  }

  :deep(.van-checkbox) {
    min-height: 40px; // 触控目标不小于 40px

    .van-checkbox__label {
      line-height: 1.3;
    }
  }
}
</style>
