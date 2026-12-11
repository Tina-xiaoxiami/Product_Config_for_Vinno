<template>
  <section data-testid="overseas-registration-comparison" aria-label="海外注册对比" v-loading="loading">
    <div ref="controls">
      <div class="compare-toolbar">
        <slot name="mode-actions" />
        <el-select v-model="left" filterable aria-label="注册对比基准" placeholder="基准国家/地区">
          <el-option value="CE" label="CE（欧盟）" :disabled="right === 'CE'" />
          <el-option v-for="country in countryOptions" :key="country.country_code" :value="country.country_code"
            :label="countryName(country.country_code)" :disabled="country.country_code === right" />
        </el-select>
        <el-select v-model="right" filterable aria-label="注册对比国家" placeholder="选择对比国家">
          <el-option value="CE" label="CE（欧盟）" :disabled="left === 'CE'" />
          <el-option v-for="country in countryOptions" :key="country.country_code" :value="country.country_code"
            :label="countryName(country.country_code)" :disabled="country.country_code === left" />
        </el-select>
        <el-select v-model="series" filterable clearable aria-label="注册系列筛选" placeholder="选择系列">
          <el-option v-for="option in seriesOptions" :key="option.source_name"
            :value="option.source_name" :label="option.source_name" />
        </el-select>
        <el-select v-model="modelKeys" multiple filterable clearable collapse-tags collapse-tags-tooltip
          aria-label="对比型号筛选" placeholder="选择型号">
          <el-option v-for="option in modelOptions" :key="option.key" :value="option.key" :label="option.name" />
        </el-select>
        <div class="compare-search">
          <el-input v-model="query" clearable placeholder="搜索型号或探头" aria-label="对比搜索型号或探头"
            @keyup.enter="appliedQuery = query.trim()" @clear="appliedQuery = ''" />
          <el-button @click="appliedQuery = query.trim()">搜索</el-button>
        </div>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon class="compare-note">
        <el-button size="small" @click="reload++">重试</el-button>
      </el-alert>
      <el-alert v-else-if="missingSources.length" :title="`${missingSources.join('、')}缺少对比资料`"
        type="warning" :closable="false" show-icon class="compare-note" />
      <el-alert v-if="optionsError && !error" :title="optionsError" type="warning" :closable="false" class="compare-note">
        <el-button size="small" @click="reload++">重试</el-button>
      </el-alert>
      <el-empty v-if="!right" description="请选择对比国家或地区" :image-size="50" />
      <div v-else-if="result" class="compare-summary">
        <el-button v-for="status in filterStatuses" :key="status" size="small" class="compare-status-filter"
          :type="statusLabels[status].type" :plain="selectedStatus !== status"
          :aria-pressed="selectedStatus === status" @click="toggleStatusFilter(status)">
          {{ statusLabels[status].label }} {{ counts[status] }}
        </el-button>
        <el-tag v-if="counts.unpaired" type="info" effect="plain"
          title="另一边的资料没有匹配到同名型号。数字是涉及的型号与探头记录数。">
          未找到同名型号 {{ counts.unpaired }}
        </el-tag>
        <el-tag v-if="counts.scope_only" type="info" effect="plain"
          title="原表仅列型号，或型号与探头的对应范围待核对。">仅有范围记录 {{ counts.scope_only }}</el-tag>
        <el-checkbox v-model="onlyDifferences" @change="selectedStatus = ''">仅差异项</el-checkbox>
        <small>按同名型号和探头对齐。未列出表示在本次资料中未找到记录。</small>
      </div>
    </div>
    <div v-if="result" ref="tableRegion" :style="{ '--registration-table-height': `${tableMaxHeight}px` }">
      <el-table ref="table" :data="pageRows" border :row-key="rowKey"
        :class="{ 'registration-paged-table': visibleRows.length > pageSize }"
        max-height="var(--registration-table-height)"
        :row-class-name="rowClass" :empty-text="emptyText">
        <el-table-column prop="model_name" label="注册型号" min-width="150" fixed="left" show-overflow-tooltip />
        <el-table-column prop="probe_model" label="探头型号" min-width="124" show-overflow-tooltip>
          <template #default="{ row }">{{ row.probe_model || '—' }}</template>
        </el-table-column>
        <el-table-column v-for="side in comparisonSides" :key="side.key" :label="countryName(side.code)" min-width="170">
          <template #default="{ row }">
            <span v-if="!row[side.key]" class="missing-evidence">未列出</span>
            <template v-else>
              <span>{{ row[side.key].model_name }}</span>
              <el-tag v-if="row[side.key].registration_status === 'in_progress'" class="tracking-status"
                type="warning" size="small" effect="plain">注册中</el-tag>
              <el-link v-if="row[side.key].ce_page" type="primary" class="evidence-link"
                :href="getOverseasCeReferenceUrl(row[side.key].ce_page)"
                :title="row[side.key].source_refs.join(' · ')" target="_blank" rel="noopener">
                原件第 {{ row[side.key].ce_page }} 页
              </el-link>
              <el-button v-else link type="primary" class="evidence-link"
                :title="row[side.key].source_refs.join(' · ')" @click="emit('open-workbook', row[side.key])">原表</el-button>
            </template>
          </template>
        </el-table-column>
        <el-table-column label="对比结果" min-width="130">
          <template #default="{ row }">
            <el-tag :type="statusLabels[row.status].type" size="small" effect="light"
              :title="row.status === 'unpaired' ? `${countryName(row.left ? right : left)}的资料中未匹配到同名型号` : undefined">
              {{ row.status === 'scope_only' ? scopeOnlyLabel(row) : statusLabels[row.status].label }}
            </el-tag>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination v-if="visibleRows.length > pageSize" v-model:current-page="page"
        aria-label="海外注册对比分页"
        :page-size="pageSize" :total="visibleRows.length" layout="prev, pager, next, total" class="compare-pagination" />
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import {
  getOverseasCeReferenceUrl,
  getOverseasRegistrationComparison,
  getOverseasRegistrationModels,
  getOverseasRegistrationSeries
} from '../api/data'
import { formatOverseasRegistrationCountry, isOverseasNewAddress } from '../utils/countryNames'
import { registrationComparisonKey, registrationModelOptions } from '../utils/overseasRegistrationModels'
import { useRegistrationTableViewport } from '../utils/useRegistrationTableViewport'

const props = defineProps({
  countries: { type: Array, default: () => [] },
  initialCountry: String,
  snapshotId: Number
})
const emit = defineEmits(['open-workbook'])
const left = ref('CE')
const right = ref(props.initialCountry === 'CE' ? '' : props.initialCountry || '')
const series = ref('')
const modelKeys = ref([])
const options = ref([])
const seriesDefinitions = ref([])
const query = ref('')
const appliedQuery = ref('')
const result = ref(null)
const reload = ref(0)
const error = ref('')
const optionsError = ref('')
const loading = ref(false)
const onlyDifferences = ref(true)
const selectedStatus = ref('')
const page = ref(1)
const pageSize = 50
const controls = ref(null)
const tableRegion = ref(null)
const table = ref(null)

const countryName = formatOverseasRegistrationCountry
const countryOptions = computed(() => props.countries.filter(country => country.country_code !== 'CE'))
const comparisonSides = computed(() => [{ key: 'left', code: left.value }, { key: 'right', code: right.value }])
const pairModels = computed(() => registrationModelOptions(options.value, [left.value, right.value], 'comparison_key'))
const seriesOptions = computed(() => {
  const available = new Set(pairModels.value.map(model => model.key))
  const trackingScopes = [left.value, right.value].filter(isOverseasNewAddress)
  const trackingModels = options.value.filter(option => trackingScopes.includes(option.country_code))
  const keysForSeries = trackingScopes.length ? new Set(trackingModels.map(option => option.comparison_key)) : available
  const definitions = seriesDefinitions.value.map(definition => ({
    source_name: definition.source_name,
    keys: new Set(definition.target_models.map(registrationComparisonKey).filter(key => available.has(key)))
  })).filter(definition => [...definition.keys].some(key => keysForSeries.has(key)))
  const byName = new Map(definitions.map(definition => [definition.source_name, definition]))
  for (const option of trackingModels) {
    if (option.tracking_scope_status !== 'needs_review' || !/series|系列/i.test(option.model_name)) continue
    if (!byName.has(option.model_name)) byName.set(option.model_name, { source_name: option.model_name, keys: new Set() })
    byName.get(option.model_name).keys.add(option.comparison_key)
  }
  return [...byName.values()]
})
const seriesKeys = computed(() => seriesOptions.value.find(option => option.source_name === series.value)?.keys)
const modelOptions = computed(() => seriesKeys.value ? pairModels.value.filter(model => seriesKeys.value.has(model.key)) : pairModels.value)
const scopedModelKeys = computed(() => modelKeys.value.length ? modelKeys.value : [...(seriesKeys.value || [])])
const statusLabels = {
  both: { type: 'success', label: '两边均列出' },
  left_only: { type: 'primary', label: '仅基准列出' },
  right_only: { type: 'warning', label: '仅对比方列出' },
  unpaired: { type: 'info', label: '未找到同名型号' },
  scope_only: { type: 'info', label: '仅有范围记录' }
}
const scopeOnlyLabel = row => [row.left, row.right].some(item => item?.tracking_scope_status === 'needs_review')
  ? '范围待核对'
  : '仅列型号'
const filterStatuses = ['left_only', 'right_only', 'both']
const toggleStatusFilter = status => {
  selectedStatus.value = selectedStatus.value === status ? '' : status
  if (selectedStatus.value === 'both') onlyDifferences.value = false
}
const counts = computed(() => {
  const totals = { both: 0, left_only: 0, right_only: 0, unpaired: 0, scope_only: 0 }
  for (const row of result.value?.rows || []) totals[row.status]++
  return totals
})
const missingSources = computed(() => result.value ? [
  result.value.left_available ? '' : countryName(left.value),
  result.value.right_available ? '' : countryName(right.value)
].filter(Boolean) : [])
const visibleRows = computed(() => (result.value?.rows || []).filter(row =>
  selectedStatus.value ? row.status === selectedStatus.value : !onlyDifferences.value || row.status !== 'both'
))
const pageRows = computed(() => visibleRows.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const tableMaxHeight = useRegistrationTableViewport({ region: tableRegion, controls, table, page, rows: visibleRows })
const emptyText = computed(() => {
  if (selectedStatus.value) return `当前范围没有「${statusLabels[selectedStatus.value].label}」的记录`
  return onlyDifferences.value && counts.value.both ? '当前范围未发现差异' : '当前范围无探头记录'
})
const rowKey = row => JSON.stringify([
  row.model_name, row.probe_model, row.left?.tracking_scope_status || row.right?.tracking_scope_status
])
const rowClass = ({ row }) => `registration-difference-${row.status}`

watch(series, () => { modelKeys.value = [] })
watch([left, right], () => {
  if (!seriesKeys.value) series.value = ''
  const available = new Set(modelOptions.value.map(model => model.key))
  modelKeys.value = modelKeys.value.filter(key => available.has(key))
})
watch(visibleRows, () => { page.value = 1 })

watch([() => props.snapshotId, reload], async (_scope, _previous, onCleanup) => {
  let cancelled = false
  onCleanup(() => { cancelled = true })
  optionsError.value = ''
  const [models, definitions] = await Promise.allSettled([getOverseasRegistrationModels(true), getOverseasRegistrationSeries()])
  if (cancelled) return
  if (models.status === 'fulfilled') options.value = models.value
  if (definitions.status === 'fulfilled') seriesDefinitions.value = definitions.value.items || []
  if (models.status === 'rejected' || definitions.status === 'rejected') {
    optionsError.value = '型号或系列选项加载失败'
  }
}, { immediate: true })

watch([left, right, () => JSON.stringify(scopedModelKeys.value), appliedQuery, () => props.snapshotId, reload],
  async ([base, comparison, , search], _previous, onCleanup) => {
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    result.value = null
    error.value = ''
    loading.value = Boolean(base && comparison && base !== comparison)
    if (!loading.value) return
    try {
      const response = await getOverseasRegistrationComparison({
        left: base, right: comparison, model_key: scopedModelKeys.value, q: search || undefined
      }, controller.signal)
      if (!controller.signal.aborted) result.value = response
    } catch (failure) {
      if (!controller.signal.aborted) error.value = failure.response?.data?.detail || '海外注册对比加载失败'
    } finally {
      if (!controller.signal.aborted) loading.value = false
    }
  }, { immediate: true })
</script>

<style scoped>
.compare-toolbar, .compare-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.compare-toolbar .el-select { width: 124px; }
.compare-search { display: flex; align-items: center; gap: 8px; flex: 1 1 190px; min-width: 0; }
.compare-search .el-input { flex: 1 1 auto; min-width: 0; }
.compare-status-filter { height: 24px; padding: 0 7px; }
.compare-status-filter + .compare-status-filter { margin-left: 0; }
.compare-summary small, .missing-evidence { color: var(--el-text-color-secondary); }
.compare-note { margin-bottom: 10px; }
.compare-pagination { justify-content: flex-end; margin-top: 10px; }
.evidence-link { margin-left: 8px; }
.tracking-status { margin-left: 6px; }
:deep(.registration-difference-left_only) { --el-table-tr-bg-color: var(--el-color-primary-light-9); }
:deep(.registration-difference-right_only) { --el-table-tr-bg-color: var(--el-color-warning-light-9); }
</style>
