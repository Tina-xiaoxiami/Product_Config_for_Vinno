<template>
  <section>
    <div class="change-summary">
      <span>{{ baseline ? '对照最近发布版本' : '首次发布' }}</span>
      <el-tag v-if="dirty" size="small" type="warning">包含尚未保存的修改</el-tag>
    </div>
    <el-empty v-if="!changes.length" description="暂无范围、共同总集或机型差异变更" :image-size="65" />
    <ProbeDataTable v-else :rows="rows" :columns="columns" table-id="workspace-draft-changes"
      :height="Math.max(160, height - 85)" :page-size="30" auto-apply-filters group-tools>
      <template #toolbar>
        <el-input v-model="search" clearable size="small" class="change-search"
          placeholder="机型 / 探头 / IPN / 功能" aria-label="搜索待发布变更" />
      </template>
    </ProbeDataTable>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import ProbeDataTable from './ProbeDataTable.vue'
import { featureCurrentName } from '../utils/featureNameStandard'
import { buildProbeDraftChanges } from '../utils/probeDraftChanges'

const props = defineProps({
  baseline: Object, draft: { type: Object, required: true }, catalog: { type: Object, required: true },
  models: { type: Array, required: true }, dirty: Boolean, height: { type: Number, default: 400 },
})
const search = ref('')
const changes = computed(() => buildProbeDraftChanges(props.baseline, props.draft, props.catalog, props.models, featureCurrentName))
const rows = computed(() => {
  const term = search.value.trim().toLowerCase()
  if (!term) return changes.value
  return changes.value.filter(row => {
    const values = row.scope === '总集范围' ? [row.before, row.after] : [row.model, row.probe, row.ipn, row.feature]
    return values.some(value => value?.toLowerCase().includes(term))
  })
})
const columns = [
  { key: 'scope', label: '范围', width: 102, fixed: true },
  { key: 'action', label: '变更', width: 89 },
  { key: 'model', label: '机型', width: 145 },
  { key: 'probe', label: '探头', width: 145 },
  { key: 'ipn', label: 'IPN', width: 100 },
  { key: 'feature', label: '功能', width: 145 },
  { key: 'field', label: '字段', width: 110 },
  { key: 'before', label: '变更前', width: 170, filter: false },
  { key: 'after', label: '变更后', width: 170, filter: false },
].map(column => ({ ...column, visible: true }))
</script>

<style scoped>
.change-summary{display:flex;align-items:center;gap:8px;font-size:13px}
.change-search{width:215px}
</style>
