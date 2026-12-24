<template>
  <el-select multiple filterable :reserve-keyword="false" :model-value="draft ?? row.sub_series"
    :disabled="disabled" :aria-label="row.name + ' 的所属子系列'" placeholder="选择子系列"
    @update:model-value="change" @visible-change="visible" @keydown.esc.capture="draft = null">
    <el-option v-for="group in options" :key="group.name" :value="group.name" :label="group.name" />
    <template #footer>可多选，收起后保存</template>
  </el-select>
</template>
<script setup>
import { computed, ref } from 'vue'
import { modelFitsSubseries, sameModelSubseries } from '../utils/assignModelSubseries'
const props = defineProps({ row: Object, series: String, groups: Array, disabled: Boolean })
const emit = defineEmits(['save'])
const options = computed(() => props.groups.filter(group =>
  props.row.sub_series.includes(group.name) || modelFitsSubseries(group, props.series)))
const draft = ref(null)
let open = false
function change(values) {
  draft.value = values
  if (!open) visible(false)
}
function visible(value) {
  open = value
  if (open) return
  if (draft.value && !sameModelSubseries(draft.value, props.row.sub_series)) emit('save', draft.value)
  draft.value = null
}
</script>
