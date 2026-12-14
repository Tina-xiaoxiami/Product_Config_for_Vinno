<template>
  <section data-testid="overseas-registration-version-comparison" aria-label="海外注册版本对比" v-loading="loading">
    <div ref="controls">
      <div class="version-toolbar">
        <slot name="mode-actions" />
        <el-select v-model="baselineId" class="snapshot-select" filterable
          aria-label="基准快照" placeholder="基准快照">
          <el-option v-for="snapshot in comparisonSnapshots" :key="snapshot.id" :value="snapshot.id"
            :label="snapshotLabel(snapshot)" :disabled="snapshot.id === targetId" />
        </el-select>
        <el-select v-model="targetId" class="snapshot-select" filterable
          aria-label="对比快照" placeholder="对比快照">
          <el-option v-for="snapshot in comparisonSnapshots" :key="snapshot.id" :value="snapshot.id"
            :label="snapshotLabel(snapshot)" :disabled="snapshot.id === baselineId" />
        </el-select>
        <el-button v-if="validPair" @click="swapSnapshots">互换</el-button>
        <el-button @click="historyVisible = true">版本记录</el-button>
        <el-select v-model="series" clearable filterable :disabled="!seriesOptions.length && !series"
          aria-label="版本对比系列" placeholder="全部系列">
          <el-option v-for="option in seriesOptions" :key="option.source_name"
            :value="option.source_name" :label="option.source_name" />
        </el-select>
      </div>
      <el-alert v-if="error || optionsError" :title="error || optionsError" type="error" show-icon :closable="false">
        <el-button size="small" @click="reload++">重试</el-button>
      </el-alert>
      <div v-if="result" class="version-summary">
        <el-button v-for="(label, change) in changes" :key="change" size="small" :type="label.type"
          :plain="selectedChange !== change" :aria-pressed="selectedChange === change"
          @click="selectedChange = selectedChange === change ? '' : change">
          {{ label.text }} {{ result.counts[change] }}
        </el-button>
        <span class="group-total">合并后 {{ result.total }} 行</span>
        <small>变化数量按型号与探头组合统计。减少表示对比快照未列出该组合。</small>
        <el-button v-if="countryKeys !== null || modelKeys !== null" link @click="clearColumnFilters">清除表头筛选</el-button>
        <el-button v-if="columnLayout.some(column => column.width)" link @click="resetWidths">恢复列宽</el-button>
      </div>
    </div>
    <el-empty v-if="!validPair" :description="comparisonSnapshots.length < 2
      ? '可对比版本不足两份，可在版本记录中查看修订或恢复历史项'
      : '请选择两个不同的海外注册快照'" :image-size="50" />
    <div v-if="validPair" ref="region" :style="{ '--registration-table-height': `${tableMaxHeight}px` }">
      <el-table ref="table" :key="layoutRevision" :data="rows" border :row-key="rowKey"
        data-table-id="overseas-snapshot-comparison" max-height="var(--registration-table-height)"
        :empty-text="emptyText" @header-dragend="resizeColumn">
        <el-table-column prop="country_code" label="国家/地区" :width="widths.country_code" min-width="156" fixed="left" show-overflow-tooltip>
          <template #header>
            <span class="version-column-heading">国家/地区<ProbeColumnFilter label="国家/地区"
              v-model="countryKeys" :values="countries" :format-value="countryName" :disabled="!countries.length" /></span>
          </template>
          <template #default="{ row }">
            {{ countryName(row.country_code) }}
            <small v-if="row.country_code.endsWith('-NEW')" class="scope-note">注册中</small>
          </template>
        </el-table-column>
        <el-table-column prop="model_name" label="注册型号" :width="widths.model_name" min-width="185" show-overflow-tooltip>
          <template #header>
            <span class="version-column-heading">注册型号<ProbeColumnFilter label="注册型号"
              v-model="modelKeys" :values="modelFilterValues" :format-value="modelFilterName" :disabled="!modelFilterValues.length" /></span>
          </template>
          <template #default="{ row }">{{ row.models.map(model => model.name).join('、') }}</template>
        </el-table-column>
        <el-table-column prop="probe_model" label="探头变化" :width="widths.probe_model" min-width="320">
          <template #default="{ row }">
            <div v-for="group in row.probe_groups" :key="[group.change, group.tracking_scope_status].join(':')" class="probe-change">
              <el-tag :type="changes[group.change].type" size="small">{{ changes[group.change].text }}</el-tag>
              <small v-if="group.tracking_scope_status">{{ trackingScopeLabel(group.tracking_scope_status) }}</small>
              <span class="probe-names" :title="probeNames(group)">{{ probeNames(group) }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="source" label="原表" :width="widths.source" min-width="105">
          <template #default="{ row }">
            <el-button link type="primary" @click="openGroupDetails(row)">查看明细</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination v-if="result && result.total > pageSize" v-model:current-page="page" aria-label="版本对比分页"
        :page-size="pageSize" :total="result.total" layout="prev, pager, next" class="version-pagination" />
    </div>

    <el-dialog v-model="historyVisible" title="海外注册版本记录" width="min(780px, 94vw)" append-to-body destroy-on-close>
      <div class="snapshot-history-toolbar">
        <el-checkbox v-model="showAllSnapshots">在对比下拉中显示修订及草稿</el-checkbox>
        <small>默认每份原件显示最新已发布快照。隐藏设置仅用于本浏览器。</small>
      </div>
      <el-empty v-if="!snapshotGroups.length" description="暂无海外注册版本" :image-size="50" />
      <div v-else class="snapshot-history">
        <details v-for="group in snapshotGroups" :key="group.key" class="snapshot-source">
          <summary>
            <strong>{{ group.snapshots[0].source_file_name }}</strong>
            <span>{{ snapshotLabel(group.latestPublished ?? group.snapshots[0]) }} · {{ group.snapshots.length }} 条快照</span>
          </summary>
          <div v-for="snapshot in group.snapshots" :key="snapshot.id" class="snapshot-history-row">
            <span>#{{ snapshot.id }} · {{ snapshotDateAndStatus(snapshot) }} · {{ snapshotRevision(snapshot) }}</span>
            <el-button v-if="snapshot.status === 'superseded'" link type="primary"
              @click="toggleSnapshotVisibility(snapshot.id)">
              {{ hiddenSnapshotIds.includes(String(snapshot.id)) ? '恢复到对比列表' : '从对比列表隐藏' }}
            </el-button>
          </div>
        </details>
      </div>
    </el-dialog>

    <el-dialog v-model="detailVisible" :title="`探头变化明细 · ${countryName(detailGroup?.country_code)}`"
      width="min(800px, 94vw)" append-to-body destroy-on-close>
      <div v-if="detailGroup" v-loading="detailLoading">
        <div v-if="detailGroup.models.length > 1" class="detail-controls">
          <el-select v-model="detailModelKey" filterable aria-label="明细型号" @change="detailPage = 1">
            <el-option v-for="model in detailGroup.models" :key="model.key" :value="model.key" :label="model.name" />
          </el-select>
        </div>
        <h3 v-else class="detail-model">{{ detailGroup.models[0].name }}</h3>
        <el-alert v-if="detailError" :title="detailError" type="error" show-icon :closable="false">
          <el-button link @click="detailRetry++">重试</el-button>
        </el-alert>
        <el-table :data="detailResult?.rows || []" border size="small" max-height="min(55vh, 460px)"
          data-table-id="overseas-snapshot-comparison-detail" empty-text="当前没有可显示的明细">
          <el-table-column prop="probe_model" label="探头型号" min-width="145" show-overflow-tooltip>
            <template #default="{ row }">{{ row.probe_model || '原表未列探头' }}</template>
          </el-table-column>
          <el-table-column prop="change" label="变化" min-width="125">
            <template #default="{ row }">
              <el-tag :type="changes[row.change].type" size="small">{{ changes[row.change].text }}</el-tag>
              <small v-if="row.tracking_scope_status" class="scope-note">{{ trackingScopeLabel(row.tracking_scope_status) }}</small>
            </template>
          </el-table-column>
          <el-table-column prop="source" label="原表" min-width="200">
            <template #default="{ row }">
              <template v-for="side in evidenceSides" :key="side.key">
                <el-button v-if="row[side.key] && side.snapshot && side.snapshot.status !== 'draft'" link type="primary"
                  :title="row[side.key]" @click="openSource(row[side.key], side.snapshot)">
                  {{ versionName(side.snapshot) }} 原表
                </el-button>
              </template>
            </template>
          </el-table-column>
        </el-table>
        <el-pagination v-if="(detailResult?.total || 0) > pageSize" v-model:current-page="detailPage"
          aria-label="探头变化明细分页" :page-size="pageSize" :total="detailResult.total"
          layout="prev, pager, next, total" class="version-pagination" />
      </div>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import ProbeColumnFilter from './ProbeColumnFilter.vue'
import {
  getOverseasRegistrationSeries,
  getOverseasSnapshotComparison,
  getOverseasSnapshotComparisonModels
} from '../api/data'
import { formatOverseasRegistrationCountry as countryName } from '../utils/countryNames'
import { registrationModelOptions, registrationSeriesOptions } from '../utils/overseasRegistrationModels'
import { groupOverseasSnapshots, visibleOverseasSnapshots } from '../utils/overseasSnapshotHistory'
import { loadPersonalList, savePersonalList } from '../utils/modelPersonalLayout'
import { loadColumnLayout, saveColumnLayout } from '../utils/tableColumnLayout'
import { useRegistrationTableViewport } from '../utils/useRegistrationTableViewport'

const props = defineProps({
  snapshots: { type: Array, default: () => [] },
  initialCountry: { type: String, default: '' },
  initialModelKeys: { type: Array, default: () => [] }
})
const emit = defineEmits(['open-workbook'])
const baselineId = ref()
const targetId = ref()
const countryKeys = ref(props.initialCountry ? [props.initialCountry] : null)
const series = ref('')
const modelKeys = ref(props.initialModelKeys.length ? [...props.initialModelKeys] : null)
const selectedChange = ref('')
const page = ref(1)
const reload = ref(0)
const loading = ref(false)
const error = ref('')
const optionsError = ref('')
const result = ref(null)
const options = ref([])
const definitions = ref([])
const controls = ref(null)
const region = ref(null)
const table = ref(null)
const pageSize = 50
const detailGroup = ref(null)
const detailVisible = ref(false)
const detailModelKey = ref('')
const detailPage = ref(1)
const detailRetry = ref(0)
const detailResult = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const layoutKey = 'overseas-snapshot-comparison-columns'
const defaultColumns = ['country_code', 'model_name', 'probe_model', 'source']
  .map(key => ({ key, visible: true }))
const storage = {
  getItem: key => window.localStorage.getItem(key),
  setItem: (key, value) => window.localStorage.setItem(key, value)
}
const historyVisible = ref(false)
const showAllSnapshots = ref(false)
const hiddenSnapshotKey = 'overseas-snapshot-comparison-hidden-history-v1'
const hiddenSnapshotIds = ref(loadPersonalList(storage, hiddenSnapshotKey, ElMessage.warning))
const toggleSnapshotVisibility = id => {
  const key = String(id)
  hiddenSnapshotIds.value = hiddenSnapshotIds.value.includes(key)
    ? hiddenSnapshotIds.value.filter(value => value !== key)
    : [...hiddenSnapshotIds.value, key]
  savePersonalList(storage, hiddenSnapshotKey, hiddenSnapshotIds.value, ElMessage.warning)
}
const columnLayout = ref(loadColumnLayout(storage, layoutKey, defaultColumns))
const layoutRevision = ref(0)
const widths = computed(() => Object.fromEntries(columnLayout.value.map(column => [column.key, column.width])))
const resizeColumn = (width, _oldWidth, column) => {
  columnLayout.value = columnLayout.value.map(item => item.key === column.property
    ? { ...item, width: Math.max(30, width) }
    : item)
  saveColumnLayout(storage, layoutKey, columnLayout.value)
}
const resetWidths = () => {
  columnLayout.value = defaultColumns
  saveColumnLayout(storage, layoutKey, columnLayout.value)
  layoutRevision.value++
}
const changes = {
  added: { text: '新增', type: 'success' },
  removed: { text: '减少', type: 'danger' },
  unchanged: { text: '相同', type: 'info' }
}
const snapshotStatuses = { active: '生效', superseded: '历史', draft: '草稿' }
const snapshotGroups = computed(() => groupOverseasSnapshots(props.snapshots))
const snapshotGroupById = computed(() => new Map(snapshotGroups.value.flatMap(group =>
  group.snapshots.map(snapshot => [snapshot.id, group])
)))
const snapshotRevision = snapshot => snapshot.revision ? `修订 ${snapshot.revision}` : '首次导入'
const snapshotDateAndStatus = snapshot =>
  `${snapshot.snapshot_date || '日期未标注'} · ${snapshotStatuses[snapshot.status]}`
const versionName = snapshot => {
  const group = snapshotGroupById.value.get(snapshot.id)
  if (!group?.versionNumber) return `草稿 #${snapshot.id}`
  const label = `版本 ${group.versionNumber}`
  return group.latestPublished.id === snapshot.id ? label : `${label} · ${snapshotRevision(snapshot)}`
}
const snapshotLabel = snapshot => `${versionName(snapshot)} · ${snapshotDateAndStatus(snapshot)}`
const comparisonSnapshots = computed(() =>
  visibleOverseasSnapshots(snapshotGroups.value, showAllSnapshots.value, hiddenSnapshotIds.value)
)
const validPair = computed(() => Boolean(baselineId.value && targetId.value && baselineId.value !== targetId.value))
const pair = computed(() => ({ baseline_id: baselineId.value, target_id: targetId.value }))
const countries = computed(() => [...new Set(options.value.map(model => model.country_code))]
  .sort((left, right) => countryName(left).localeCompare(countryName(right), 'zh-CN')))
const countryModels = computed(() => options.value.filter(model =>
  countryKeys.value == null || countryKeys.value.includes(model.country_code)
))
const modelFilterOptions = computed(() => registrationModelOptions(options.value, countries.value))
const modelFilterValues = computed(() => modelFilterOptions.value.map(model => model.key))
const modelFilterNames = computed(() => new Map(modelFilterOptions.value.map(model => [model.key, model.name])))
const modelFilterName = key => modelFilterNames.value.get(key) ?? key
const seriesOptions = computed(() => registrationSeriesOptions(countryModels.value, definitions.value))
const seriesKeys = computed(() => seriesOptions.value.find(option => option.source_name === series.value)?.keys)
const filters = computed(() => {
  const seriesModels = series.value
    ? new Set(countryModels.value.filter(model => seriesKeys.value?.has(model.comparison_key)).map(model => model.model_key))
    : null
  const models = seriesModels
    ? (modelKeys.value ?? [...seriesModels]).filter(key => seriesModels.has(key))
    : modelKeys.value
  return {
    country_key: countryKeys.value ?? undefined,
    model_key: models ?? undefined,
    change: selectedChange.value || undefined
  }
})
const clearColumnFilters = () => { countryKeys.value = null; modelKeys.value = null }
const rows = computed(() => result.value?.rows || [])
const evidenceSides = computed(() => [
  { key: 'baseline_ref', snapshot: props.snapshots.find(snapshot => snapshot.id === baselineId.value) },
  { key: 'target_ref', snapshot: props.snapshots.find(snapshot => snapshot.id === targetId.value) }
])
const emptyText = computed(() => selectedChange.value
  ? `当前范围没有「${changes[selectedChange.value].text}」记录`
  : '当前范围没有新增或减少记录')
const tableMaxHeight = useRegistrationTableViewport({ region, controls, table, page, rows })
const rowKey = row => JSON.stringify([row.country_code, row.models[0].key])
const trackingScopeLabel = status => status === 'model_only' ? '仅列型号' : '范围待核对'
const probeNames = group => group.probes.filter(Boolean).join('、') || '原表未列探头'
const openGroupDetails = group => {
  detailGroup.value = group
  detailModelKey.value = group.models[0].key
  detailPage.value = 1
  detailVisible.value = true
}
const swapSnapshots = () => {
  [baselineId.value, targetId.value] = [targetId.value, baselineId.value]
}
const openSource = (sourceRef, snapshot) => emit('open-workbook', {
  snapshot_id: snapshot.id, source_document_id: snapshot.source_document_id, source_ref: sourceRef
})

watch(comparisonSnapshots, snapshots => {
  const available = new Set(snapshots.map(snapshot => snapshot.id))
  if (available.has(baselineId.value) && available.has(targetId.value)) return
  const target = snapshots.find(snapshot => snapshot.status === 'active')
    ?? snapshots.find(snapshot => snapshot.status === 'superseded') ?? snapshots[0]
  const baseline = snapshots.find(snapshot => snapshot.id < target?.id)
  targetId.value = target?.id
  baselineId.value = baseline?.id ?? snapshots.find(snapshot => snapshot.id !== target?.id)?.id
}, { immediate: true })

watch(pair, () => {
  detailVisible.value = false
  selectedChange.value = ''
  options.value = []
  result.value = null
  page.value = 1
})
watch(filters, () => { page.value = 1; detailVisible.value = false })

watch([detailVisible, detailModelKey, detailPage, detailRetry], async ([visible, model, pageNumber], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  detailResult.value = null
  detailError.value = ''
  detailLoading.value = Boolean(visible && model && detailGroup.value)
  if (!detailLoading.value) return
  try {
    const response = await getOverseasSnapshotComparison({
      ...pair.value, change: filters.value.change, country_code: detailGroup.value.country_code, model_key: [model],
      skip: (pageNumber - 1) * pageSize, limit: pageSize
    }, controller.signal)
    if (!controller.signal.aborted) detailResult.value = response
  } catch {
    if (!controller.signal.aborted) detailError.value = '探头变化明细加载失败'
  } finally {
    if (!controller.signal.aborted) detailLoading.value = false
  }
})

watch([pair, reload], async (_, _previous, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  optionsError.value = ''
  if (!validPair.value) return
  try {
    const [models, mappings] = await Promise.all([
      getOverseasSnapshotComparisonModels(pair.value, controller.signal),
      getOverseasRegistrationSeries()
    ])
    if (controller.signal.aborted) return
    options.value = models
    definitions.value = mappings.items || []
  } catch {
    if (!controller.signal.aborted) optionsError.value = '国家、系列或型号选项加载失败'
  }
}, { immediate: true })

watch([pair, filters, page, reload], async (_, _previous, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  error.value = ''
  loading.value = validPair.value
  if (!loading.value) return
  if (filters.value.country_key?.length === 0 || filters.value.model_key?.length === 0) {
    result.value = { rows: [], counts: { added: 0, removed: 0, unchanged: 0 }, total: 0 }
    loading.value = false
    return
  }
  try {
    const response = await getOverseasSnapshotComparison({
      ...pair.value, ...filters.value, grouped: true, skip: (page.value - 1) * pageSize, limit: pageSize
    }, controller.signal)
    if (!controller.signal.aborted) result.value = response
  } catch (failure) {
    if (controller.signal.aborted) return
    result.value = null
    error.value = failure.response?.data?.detail || '版本对比加载失败'
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })
</script>

<style scoped>
.version-toolbar, .version-summary { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px; }
.version-toolbar .el-select { width: 140px; }
.version-toolbar .snapshot-select { width: 183px; }
.version-summary .el-button + .el-button { margin-left: 0; }
.version-summary small, .scope-note, .probe-change small { color: var(--el-text-color-secondary); }
.group-total { font-weight: 600; }
.version-column-heading { display: inline-flex; align-items: center; gap: 4px; }
.scope-note { margin-left: 6px; }
.version-pagination { justify-content: flex-end; margin-top: 10px; }
.probe-change { display: flex; align-items: center; gap: 8px; }
.probe-change + .probe-change { margin-top: 4px; }
.probe-change small { flex-shrink: 0; white-space: nowrap; }
.probe-names { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.detail-controls, .detail-model { margin: 0 0 12px; }
.detail-controls .el-select { width: 240px; max-width: 100%; }
.snapshot-history-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin-bottom: 12px; }
.snapshot-history-toolbar small, .snapshot-source summary span { color: var(--el-text-color-secondary); }
.snapshot-history { max-height: 55vh; overflow: auto; }
.snapshot-source { border: 1px solid var(--el-border-color); border-radius: 6px; margin-bottom: 8px; }
.snapshot-source summary { cursor: pointer; padding: 10px; overflow-wrap: anywhere; }
.snapshot-source summary span { display: block; margin: 5px 0 0 16px; }
.snapshot-history-row { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 4px 10px; padding: 5px 10px 5px 24px; border-top: 1px solid var(--el-border-color-lighter); }
</style>
