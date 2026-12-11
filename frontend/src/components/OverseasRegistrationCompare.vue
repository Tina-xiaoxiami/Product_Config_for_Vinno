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
        <el-tag type="primary" effect="light">仅基准列出 {{ counts.left_only }}</el-tag>
        <el-tag type="warning" effect="light">仅对比方列出 {{ counts.right_only }}</el-tag>
        <el-tag type="success" effect="plain">两边均列出 {{ counts.both }}</el-tag>
        <el-tag v-if="counts.unpaired" type="info" effect="plain">型号待对照 {{ counts.unpaired }}</el-tag>
        <el-checkbox v-model="onlyDifferences">仅差异项</el-checkbox>
        <el-link v-if="result.ce_title" type="primary" :href="getOverseasCeReferenceUrl()" target="_blank" rel="noopener">
          查看 CE 原件（{{ result.ce_title }}）
        </el-link>
        <small>按同名型号和探头对齐。未列出表示在本次资料中未找到记录。</small>
      </div>
    </div>
    <div v-if="result" ref="tableRegion">
      <el-table ref="table" :data="pageRows" border :row-key="rowKey"
        :height="visibleRows.length > pageSize ? tableMaxHeight : undefined" :max-height="tableMaxHeight"
        :row-class-name="rowClass" :empty-text="emptyText">
        <el-table-column prop="model_name" label="注册型号" min-width="150" fixed="left" show-overflow-tooltip />
        <el-table-column prop="probe_model" label="探头型号" min-width="124" show-overflow-tooltip />
        <el-table-column v-for="side in comparisonSides" :key="side.key" :label="countryName(side.code)" min-width="170">
          <template #default="{ row }">
            <span v-if="!row[side.key]" class="missing-evidence">未列出</span>
            <template v-else>
              <span>{{ row[side.key].model_name }}</span>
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
            <el-tag :type="statusLabels[row.status].type" size="small" effect="light">
              {{ statusLabels[row.status].label }}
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
import { formatCountryCode } from '../utils/countryNames'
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
const page = ref(1)
const pageSize = 50
const controls = ref(null)
const tableRegion = ref(null)
const table = ref(null)

const countryName = code => code === 'CE' ? 'CE（欧盟）' : formatCountryCode(code)
const countryOptions = computed(() => props.countries.filter(country => country.country_code !== 'CE'))
const comparisonSides = computed(() => [{ key: 'left', code: left.value }, { key: 'right', code: right.value }])
const pairModels = computed(() => registrationModelOptions(options.value, [left.value, right.value], 'comparison_key'))
const seriesOptions = computed(() => {
  const available = new Set(pairModels.value.map(model => model.key))
  return seriesDefinitions.value.map(definition => ({
    source_name: definition.source_name,
    keys: new Set(definition.target_models.map(registrationComparisonKey).filter(key => available.has(key)))
  })).filter(definition => definition.keys.size)
})
const seriesKeys = computed(() => seriesOptions.value.find(option => option.source_name === series.value)?.keys)
const modelOptions = computed(() => seriesKeys.value ? pairModels.value.filter(model => seriesKeys.value.has(model.key)) : pairModels.value)
const scopedModelKeys = computed(() => modelKeys.value.length ? modelKeys.value : [...(seriesKeys.value || [])])
const statusLabels = {
  both: { type: 'success', label: '两边均列出' },
  left_only: { type: 'primary', label: '仅基准列出' },
  right_only: { type: 'warning', label: '仅对比方列出' },
  unpaired: { type: 'info', label: '型号待对照' }
}
const counts = computed(() => {
  const totals = { both: 0, left_only: 0, right_only: 0, unpaired: 0 }
  for (const row of result.value?.rows || []) totals[row.status]++
  return totals
})
const missingSources = computed(() => result.value ? [
  result.value.left_available ? '' : countryName(left.value),
  result.value.right_available ? '' : countryName(right.value)
].filter(Boolean) : [])
const visibleRows = computed(() => (result.value?.rows || []).filter(row => !onlyDifferences.value || row.status !== 'both'))
const pageRows = computed(() => visibleRows.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const tableMaxHeight = useRegistrationTableViewport({ region: tableRegion, controls, table, page, rows: visibleRows })
const emptyText = computed(() => onlyDifferences.value && counts.value.both ? '当前范围未发现差异' : '当前范围无探头记录')
const rowKey = row => JSON.stringify([row.model_name, row.probe_model])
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
.compare-summary small, .missing-evidence { color: var(--el-text-color-secondary); }
.compare-note { margin-bottom: 10px; }
.compare-pagination { justify-content: flex-end; margin-top: 10px; }
.evidence-link { margin-left: 8px; }
:deep(.registration-difference-left_only) { --el-table-tr-bg-color: var(--el-color-primary-light-9); }
:deep(.registration-difference-right_only) { --el-table-tr-bg-color: var(--el-color-warning-light-9); }
</style>
