<template>
  <span v-if="!editing" class="inline-name">
    <span>{{ name }}</span>
    <el-button link type="primary" :icon="EditPen" :disabled="disabled" :aria-label="label"
      :title="kind === '系列' ? '重命名整个系列，影响该系列全部型号' : label" @click.stop="start" />
  </span>
  <span v-else class="inline-name" @click.stop @keydown.stop @dragstart.stop>
    <el-input ref="input" v-model="draft" size="small" :aria-label="kind + '新名称'" maxlength="200"
      :disabled="disabled" @keydown.enter.prevent="event => !event.isComposing && submit()" @keydown.esc="editing = false" />
    <el-button link type="primary" :icon="Check" :disabled="disabled || !draft.trim()" :aria-label="'保存' + kind + '名称'" @click="submit" />
    <el-button link :icon="Close" :disabled="disabled" aria-label="取消改名" @click="editing = false" />
  </span>
</template>

<script setup>
import { ref, computed, nextTick } from 'vue'
import { EditPen, Check, Close } from '@element-plus/icons-vue'
const props = defineProps({ name: String, kind: String, disabled: Boolean, save: Function })
const label = computed(() => '重命名' + props.kind + ' ' + props.name)
const input = ref()
const editing = ref(false)
const draft = ref('')
async function start() {
  draft.value = props.name
  editing.value = true
  await nextTick()
  input.value?.select()
}
async function submit() {
  const name = draft.value.trim()
  if (!name || props.disabled) return
  if (name === props.name || await props.save(name)) editing.value = false
}
</script>

<style scoped>
.inline-name { display: flex; align-items: center; gap: 4px; flex: 1; min-width: 0; }
.inline-name > span { overflow-wrap: anywhere; }
.inline-name .el-button { margin: 0; min-width: 22px; min-height: 24px; }
</style>
