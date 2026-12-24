<template>
  <div class="models-page">
    <el-card shadow="never" class="models-card">
      <template #header>
        <div class="card-header">
          <div class="header-actions">
            <el-button :icon="Plus" @click="openSeriesDialog">新增系列</el-button>
            <SubseriesEditor ref="subseriesEditorRef" button-label="管理子系列与组合" @saved="loadData" />
            <el-button type="primary" :icon="Plus" @click="handleCreate" :disabled="loading || !!loadError">新增型号</el-button>
          </div>
        </div>
      </template>

      <el-alert v-if="loadError" :title="loadError" type="error" :closable="false"><el-button link @click="loadData">重新加载</el-button></el-alert>
      <div class="model-workspace">
        <aside class="group-navigation" aria-label="型号分组">
          <div class="group-navigation-header"><span>型号分组</span><ModelGroupDisplaySettings :nodes="allGroupNodes" :model-value="hiddenGroupKeys" @update:model-value="applyGroupDisplay" /><el-tooltip content="在此统一维护分组，配置管理和白皮书共用"><el-icon class="group-info" tabindex="0" aria-label="分组说明"><InfoFilled /></el-icon></el-tooltip></div>
          <el-tree draggable :allow-drag="node => node.key !== 'all'" :allow-drop="allowGroupDrop" @node-drop="rememberGroupDrop" :indent="14" :data="groupNodes" node-key="key" default-expand-all highlight-current :current-node-key="selectedGroup" :expand-on-click-node="false" @node-click="selectGroup">
            <template #default="{ data }">
              <span class="group-node" :class="{ 'group-combination': data.children }">
                <el-icon class="group-node-icon"><component :is="data.children ? Collection : data.key === 'all' ? Grid : Folder" /></el-icon>
                <InlineGroupName v-if="isNamedGroup(data)" :name="data.label" :kind="data.children ? '组合' : '子系列'"
                  :disabled="busy" :save="name => changeGroup(data, { name })" />
                <span v-else class="group-node-label">{{ data.label }}</span>
                <small class="group-count">{{ data.ids.length }}</small>
              </span>
            </template>
          </el-tree>
        </aside>
        <section class="model-results">
          <div class="model-toolbar"><div class="model-result-heading"><span>{{ currentGroup?.label || '全部型号' }}</span><span class="model-result-count">{{ total }} 个型号</span></div>
          <template v-if="isNamedGroup(currentGroup) && !currentGroup.children">
            <el-select v-model="adding" multiple filterable collapse-tags collapse-tags-tooltip :reserve-keyword="false"
              aria-label="添加已有机型" placeholder="＋ 添加已有机型" :disabled="busy" style="width: 190px" no-data-text="暂无可添加机型">
              <el-option v-for="item in candidates" :key="item.id" :value="item.id" :label="item.label" />
            </el-select>
            <el-button v-if="adding.length" class="add-members" type="primary" :disabled="busy" @click="changeGroup(currentGroup, { ids: adding })">添加 ({{ adding.length }})</el-button>
          </template>
          <el-input v-model="search" class="model-search" clearable placeholder="搜索型号 / 描述" aria-label="搜索型号" /><el-checkbox v-model="showDisabled" size="small" @change="loadData">显示已停用</el-checkbox><TableColumnSettings :model-value="columnLayout" :defaults="MODEL_TABLE_COLUMNS" @update:model-value="applyColumnLayout" /></div>
      <div class="model-table-area">
      <el-table :key="columnStructureKey" @dragover.prevent="rowDragOver" @drop.prevent="dropModelRow" :row-class-name="({ row }) => String(row.id) === dragOverId ? 'model-drop-target' : ''" @header-dragend="resizeColumn" ref="tableRef" :data="tableData" border stripe v-loading="loading" row-key="id" height="100%" size="small">
        <el-table-column width="36" fixed="left" class-name="model-drag-column">
          <template #default="{ row }"><span class="model-row-drag" tabindex="0" :data-model-id="row.id" :draggable="!loading" :aria-label="'拖动排序型号 ' + row.name" title="拖动调整个人显示顺序，自动保存；也可按 Alt + ↑ / ↓" @keydown.alt.up.prevent="moveModelByKeyboard(row.id, -1)" @keydown.alt.down.prevent="moveModelByKeyboard(row.id, 1)" @dragstart="startModelDrag($event, row.id)" @dragend="clearModelDrag">⠿</span></template>
        </el-table-column>
        <el-table-column v-for="column in displayedColumns" :key="column.key" :prop="column.key" :label="column.label" :width="column.width" :min-width="30" :fixed="column.fixed ? 'left' : false" show-overflow-tooltip>
          <template #default="{ row }">
            <InlineGroupName v-if="column.key === 'series_id'" :key="row.series_id" kind="系列"
              :name="seriesFor(row) || String(row.series_id)" :disabled="busy || !seriesFor(row)" :save="name => renameSeries(row, name)" />
            <ModelMembershipSelect v-else-if="column.key === 'sub_series' && row.sub_series?.length"
              :row="row" :series="seriesFor(row)" :groups="sharedGroups.groups" :disabled="busy" @save="values => changeMembership(row, values)" />
            <div v-else-if="column.key === 'sub_series'" class="registration-mappings"><el-select v-if="!row.sub_series?.length" :model-value="null" filterable allow-create default-first-option :disabled="assigningSubseries !== null || loading" :loading="assigningSubseries === row.id" placeholder="选择或输入新子系列" :aria-label="'为 ' + row.name + ' 添加子系列'" style="width: 100%; min-width: 140px" @change="name => assignSubseries(row, name)">
              <el-option v-for="group in sharedGroups.groups || []" :key="group.name" :value="group.name" :label="group.name" :disabled="!modelFitsSubseries(group, seriesList.find(series => series.id === row.series_id)?.name)" />
            </el-select></div>
            <template v-else-if="column.key === 'registration_packages'">
              <div v-if="row.registration_packages?.length" class="registration-mappings">
                <el-tag v-for="mapping in row.registration_packages" :key="mapping.registration_package_id" :type="mapping.is_enabled ? 'success' : 'info'" effect="plain">{{ mapping.registration_number }} · {{ mapping.registration_model_name }} · {{ mapping.is_enabled ? '已启用' : '未启用' }}</el-tag>
              </div>
              <span v-else class="unmapped-registration">未映射注册证</span>
            </template>
            <span v-else-if="column.key === 'name'" :title="row.source_uuid || row.name">{{ row.display_name || row.name }}</span>
            <template v-else-if="column.key === 'status'"><el-tag :type="getStatusType(row.status)">{{ row.status || '生产中' }}</el-tag><el-tag v-if="row.is_enabled === false" type="info">已停用</el-tag></template>
            <span v-else-if="column.key === 'created_at'">{{ formatTime(row.created_at) }}</span>
            <span v-else>{{ row[column.key] }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right" class-name="model-actions">
          <template #default="{ row }">
            <el-button size="small" @click="handleEdit(row)">编辑</el-button>
            <el-button size="small" :type="row.is_enabled === false ? 'success' : 'warning'" :loading="changingModelId === row.id" :disabled="changingModelId !== null" @click="handleToggleEnabled(row)">{{ row.is_enabled === false ? '启用' : '停用' }}</el-button>
            <CompetitorComparisonLink :model="row" />
          </template>
        </el-table-column>
      </el-table>
      </div>

      <div class="pagination-wrapper" v-if="total > 0">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @size-change="currentPage = 1"
        />
      </div>
        </section>
      </div>
    </el-card>

    <el-dialog v-model="seriesDialogVisible" title="新增系列" width="min(400px, calc(100vw - 32px))" :before-close="closeSeriesDialog" @opened="seriesNameInput?.focus()">
      <el-form label-width="80px" @submit.prevent="saveNewSeries">
        <el-form-item label="系列名称"><el-input ref="seriesNameInput" v-model="seriesName" :disabled="savingSeries" maxlength="100" placeholder="请输入系列名称" @keyup.enter="saveNewSeries" /></el-form-item>
      </el-form>
      <template #footer><el-button :disabled="savingSeries" @click="closeSeriesDialog()">取消</el-button><el-button type="primary" :loading="savingSeries" @click="saveNewSeries">保存</el-button></template>
    </el-dialog>
    <!-- 新增/编辑对话框 -->
    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑型号' : '新增型号'" width="min(500px, calc(100vw - 32px))"
      :before-close="closeModelDialog" :close-on-click-modal="!saving" :close-on-press-escape="!saving" :show-close="!saving">
      <el-form :model="form" label-width="100px" :disabled="saving">
        <el-form-item label="所属系列">
          <el-select v-model="form.series_id" :disabled="!!editingId" placeholder="请选择所属系列">
            <el-option v-for="series in seriesList" :key="series.id" :label="series.name" :value="series.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="editingId" label="所属子系列">
          <el-select v-model="selectedSubseries" multiple filterable clearable style="width:100%"
            aria-label="所属子系列" placeholder="选择子系列">
            <el-option v-for="group in subseriesOptions" :key="group.name" :label="group.name" :value="group.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="型号名称">
          <el-input v-model="form.name" aria-label="型号名称" placeholder="请输入型号名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" placeholder="可选" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" placeholder="选择状态">
            <el-option label="生产中" value="生产中" />
            <el-option label="研发中" value="研发中" />
            <el-option label="停产" value="停产" />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="form.sort_order" :min="0" :max="999" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="closeModelDialog()">取消</el-button>
        <el-button type="primary" @click="handleSave" :loading="saving">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted, onActivated, onDeactivated, watch, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Collection, Grid, Folder, InfoFilled } from '@element-plus/icons-vue'
import InlineGroupName from '../components/InlineGroupName.vue'
import ModelMembershipSelect from '../components/ModelMembershipSelect.vue'
import { groupChange } from '../utils/inlineModelGroups'
import { updateSeries, getSeriesList, createSeries, getModels, getSubseries, saveSubseries, createModel, updateModel, setModelEnabled } from '../api/data'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import SubseriesEditor from '../components/SubseriesEditor.vue'
import TableColumnSettings from '../components/TableColumnSettings.vue'
import ModelGroupDisplaySettings from '../components/ModelGroupDisplaySettings.vue'
import CompetitorComparisonLink from '../components/CompetitorComparisonLink.vue'
import { orderManagementGroups, rememberGroupSiblingOrder, orderModelCatalog, moveModelToTarget, visibleManagementGroups, loadPersonalList, savePersonalList } from '../utils/modelPersonalLayout'
import { MODEL_TABLE_COLUMNS, loadColumnLayout, saveColumnLayout, normalizeColumnLayout } from '../utils/tableColumnLayout'
import { applySharedMemberships, buildManagementGroups, loadCompleteModelCatalog, createGroupEditorRequest } from '../utils/modelManagementGroups'
import { assignModelSubseriesPayload, editModelSubseriesPayload, modelFitsSubseries, modelSubseriesMemberships, sameModelSubseries } from '../utils/assignModelSubseries'
import { formatTime } from '../utils/modelHelpers'

const columnStorageKey = 'models-table-column-layout-v1'
const columnStorage = { getItem: key => localStorage.getItem(key), setItem: (key, value) => localStorage.setItem(key, value) }
const columnLayout = ref(loadColumnLayout(columnStorage, columnStorageKey, MODEL_TABLE_COLUMNS, message => ElMessage.warning(message)))
const displayedColumns = computed(() => columnLayout.value.filter(column => column.visible))
const columnStructureKey = computed(() => displayedColumns.value.map(column => `${column.key}:${column.fixed}`).join('|'))
const applyColumnLayout = columns => {
  columnLayout.value = normalizeColumnLayout(MODEL_TABLE_COLUMNS, columns)
  saveColumnLayout(columnStorage, columnStorageKey, columnLayout.value, message => ElMessage.warning(message))
}
const resizeColumn = (width, _oldWidth, column) => {
  if (!columnLayout.value.some(item => item.key === column.property)) return
  applyColumnLayout(columnLayout.value.map(item => item.key === column.property ? { ...item, width: Math.max(30, width) } : item))
}

const seriesList = ref([])
const seriesDialogVisible = ref(false), seriesName = ref(''), savingSeries = ref(false), seriesNameInput = ref(null)
const openSeriesDialog = () => { seriesName.value = ''; seriesDialogVisible.value = true }
const closeSeriesDialog = async done => {
  if (savingSeries.value) return
  if (seriesName.value.trim()) {
    try { await ElMessageBox.confirm('系列尚未保存，确定放弃修改？', '未保存的系列', {confirmButtonText:'放弃修改',cancelButtonText:'继续编辑',type:'warning'}) }
    catch { return }
  }
  seriesDialogVisible.value = false
  if (typeof done === 'function') done()
}
const saveNewSeries = async () => {
  if (savingSeries.value) return
  const name = seriesName.value.trim()
  if (!name) { ElMessage.warning('请输入系列名称'); return }
  if (seriesList.value.some(series => series.name.trim() === name)) { ElMessage.warning('此系列已存在'); return }
  savingSeries.value = true
  try {
    const created = await createSeries({ name })
    seriesList.value = [...seriesList.value.filter(series => series.id !== created.id), created]
    seriesDialogVisible.value = false
    ElMessage.success('系列已新增，可在新增型号时选择')
  } catch (error) { ElMessage.error(error.response?.data?.detail || '新增系列失败，请重试') }
  finally { savingSeries.value = false }
}
const catalog = ref([])
const showDisabled = ref(false)
const sharedGroups = ref({})
const assigningSubseries = ref(null)
const assignSubseries = async (row, name) => {
  if (assigningSubseries.value !== null || !name) return
  assigningSubseries.value = row.id
  try {
    const latest = await getSubseries()
    await saveSubseries(assignModelSubseriesPayload(latest, row.id, name))
    ElMessage.success('已添加子系列，分组关系已同步')
    await loadData()
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || error.message || '添加失败，请重试')
  } finally { assigningSubseries.value = null }
}
const selectedGroup = ref('all')
const search = ref('')
const loadError = ref('')
const rowOrderKey = 'models-personal-row-order-v1'
const groupDisplayKey = 'models-personal-group-display-v1'
const savedRowOrder = ref(loadPersonalList(columnStorage, rowOrderKey, message => ElMessage.warning(message)))
const hiddenGroupKeys = ref(loadPersonalList(columnStorage, groupDisplayKey, message => ElMessage.warning(message)))
const groupOrderKey = 'models-personal-group-order-v1'
const savedGroupOrder = ref(loadPersonalList(columnStorage, groupOrderKey, message => ElMessage.warning(message)))
const allGroupNodes = computed(() => orderManagementGroups(buildManagementGroups(catalog.value, sharedGroups.value), savedGroupOrder.value))
const allowGroupDrop = (source, target, type) => type !== 'inner' && target.key !== 'all' && source.parent === target.parent
const rememberGroupDrop = (_source, target) => {
  const siblings = target.parent.childNodes.map(node => node.key)
  savedGroupOrder.value = rememberGroupSiblingOrder(allGroupNodes.value, siblings)
  savePersonalList(columnStorage, groupOrderKey, savedGroupOrder.value, message => ElMessage.warning(message))
}
const groupNodes = computed(() => visibleManagementGroups(allGroupNodes.value, hiddenGroupKeys.value))
const applyGroupDisplay = hidden => {
  hiddenGroupKeys.value = hidden
  savePersonalList(columnStorage, groupDisplayKey, hidden, message => ElMessage.warning(message))
  if (!currentGroup.value) selectedGroup.value = 'all'
}
const currentGroup = computed(() => groupNodes.value.flatMap(node => [node, ...(node.children || [])]).find(node => node.key === selectedGroup.value))
const isNamedGroup = node => node && !['all', 'ungrouped'].includes(node.key)
const busy = computed(() => loading.value || assigningSubseries.value !== null)
const seriesFor = row => seriesList.value.find(item => item.id === row.series_id)?.name
const adding = ref([])
watch(selectedGroup, () => { adding.value = [] })
const candidates = computed(() => {
  const target = sharedGroups.value.groups?.find(group => group.name === currentGroup.value?.label)
  if (!target) return []
  return catalog.value.filter(row => !target.model_ids.includes(row.id) && modelFitsSubseries(target, seriesFor(row)))
    .map(row => ({ id: row.id, label: row.name + '（' + seriesFor(row) + ' · ' + (row.source_uuid || row.id) + '）' }))
})
async function saveInline(action) {
  if (busy.value) return false
  assigningSubseries.value = 'inline'
  try {
    await action()
    ElMessage.success('已保存')
    return true
  } catch (error) {
    ElMessage.error(error.response?.data?.detail || error.message || '保存失败')
    return false
  } finally { assigningSubseries.value = null }
}
function applyGroups(data) {
  sharedGroups.value = data
  catalog.value = [...applySharedMemberships(new Map(catalog.value.map(row => [row.id, row])), data.groups).values()]
  currentPage.value = Math.min(currentPage.value, Math.max(1, Math.ceil(total.value / pageSize.value)))
}
const changeMembership = (row, values) => saveInline(async () => {
  const payload = editModelSubseriesPayload(sharedGroups.value, row.id, row.sub_series, values)
  if (payload) applyGroups(await saveSubseries(payload))
})
const changeGroup = (node, change) => saveInline(async () => {
  const saved = await saveSubseries(groupChange(sharedGroups.value, node, change))
  if (change.ids) adding.value = []
  if (change.name) preserveGroupKeys(saved)
  applyGroups(saved)
})
// Renaming keeps the order of definitions and memberships, including repeated children.
function preserveGroupKeys(saved) {
  const keys = data => buildManagementGroups(catalog.value, data)
    .flatMap(node => [node, ...(node.children || [])]).map(node => node.key)
  const before = keys(sharedGroups.value)
  const after = keys(saved)
  if (before.length !== after.length) return
  const renamed = new Map(before.map((key, index) => [key, after[index]]))
  selectedGroup.value = renamed.get(selectedGroup.value) || 'all'
  for (const [items, key] of [[hiddenGroupKeys, groupDisplayKey], [savedGroupOrder, groupOrderKey]]) {
    items.value = items.value.map(item => renamed.get(item) || item)
    savePersonalList(columnStorage, key, items.value, message => ElMessage.warning(message))
  }
}
const renameSeries = (row, name) => saveInline(async () => {
  const previous_name = seriesFor(row)
  await updateSeries(row.series_id, { name, previous_name })
  preserveGroupKeys({ ...sharedGroups.value, groups: sharedGroups.value.groups.map(group =>
    group.series === previous_name ? { ...group, series: name } : group) })
  await loadSeries()
})
const filteredModels = computed(() => {
  const ids = new Set(currentGroup.value?.ids || [])
  const query = search.value.trim().toLocaleLowerCase()
  return catalog.value.filter(model => ids.has(String(model.id)) && (!query || [model.name, model.source_uuid, model.description, ...(model.sub_series || [])].some(value => String(value || '').toLocaleLowerCase().includes(query))))
})
const tableData = computed(() => filteredModels.value.slice((currentPage.value - 1) * pageSize.value, currentPage.value * pageSize.value))
const subseriesEditorRef = ref(null)
const route = useRoute(), router = useRouter()
let pageActive = true
const editorRequest = createGroupEditorRequest({
  isRequested: () => route.query.editSubseries === '1',
  isActive: () => pageActive && route.path === '/models',
  consume: () => {
    const query = { ...route.query }; delete query.editSubseries
    return router.replace({ path: route.path, query })
  },
  nextTick,
  open: () => subseriesEditorRef.value?.open()
})
const openRequestedEditor = () => editorRequest.run()
watch(() => route.query.editSubseries, openRequestedEditor)
watch([search, selectedGroup, showDisabled], () => { currentPage.value = 1 })
const selectGroup = node => { selectedGroup.value = node.key }
const loading = ref(false)
const total = computed(() => filteredModels.value.length)
const currentPage = ref(1)
const pageSize = ref(20)
const tableRef = ref(null)

// Personal ordering never rewrites the shared catalog's business sort_order.
const draggedModelId = ref(null), dragOverId = ref(null)
const modelIdAtEvent = event => event.target.closest('tr')?.querySelector('[data-model-id]')?.dataset.modelId
const startModelDrag = (event, id) => {
  draggedModelId.value = String(id)
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', String(id))
}
const clearModelDrag = () => { draggedModelId.value = null; dragOverId.value = null }
const rowDragOver = event => { if (draggedModelId.value) dragOverId.value = modelIdAtEvent(event) || null }
const moveModelByKeyboard = (id, direction) => {
  if (loading.value) return
  const index = filteredModels.value.findIndex(model => model.id === id)
  const target = filteredModels.value[index + direction]
  if (!target) return
  catalog.value = moveModelToTarget(catalog.value, id, target.id)
  savedRowOrder.value = catalog.value.map(model => String(model.id))
  savePersonalList(columnStorage, rowOrderKey, savedRowOrder.value, message => ElMessage.warning(message))
}
const dropModelRow = event => {
  const target = modelIdAtEvent(event)
  if (draggedModelId.value && target && !loading.value) {
    catalog.value = moveModelToTarget(catalog.value, draggedModelId.value, target)
    savedRowOrder.value = catalog.value.map(model => String(model.id))
    savePersonalList(columnStorage, rowOrderKey, savedRowOrder.value, message => ElMessage.warning(message))
  }
  clearModelDrag()
}

const dialogVisible = ref(false)
const editingId = ref(null)
const saving = ref(false)
const form = reactive({
  series_id: null,
  name: '',
  description: '',
  status: '生产中',
  sort_order: 0
})
const selectedSubseries = ref([])
const savedSubseries = ref([])
const savedModel = ref('')
const savedModelName = ref('')
const subseriesOptions = computed(() => {
  const series = seriesList.value.find(item => item.id === form.series_id)?.name
  return (sharedGroups.value.groups || []).filter(group =>
    savedSubseries.value.includes(group.name) || modelFitsSubseries(group, series))
})
const modelFields = () => ({ name: form.name, description: form.description, status: form.status, sort_order: form.sort_order })
const modelFormSnapshot = () => JSON.stringify([form.series_id, modelFields()])
const subseriesDirty = computed(() => !sameModelSubseries(savedSubseries.value, selectedSubseries.value))
const modelDialogDirty = computed(() => subseriesDirty.value || modelFormSnapshot() !== savedModel.value)
function beforeModelDialogUnload(event) {
  if (pageActive && dialogVisible.value && (saving.value || modelDialogDirty.value)) {
    event.preventDefault()
    event.returnValue = ''
  }
}
async function canCloseModelDialog() {
  if (saving.value) return false
  if (!modelDialogDirty.value) return true
  try {
    await ElMessageBox.confirm('型号还有未保存的修改，确定放弃？', '未保存的修改',
      { confirmButtonText: '放弃修改', cancelButtonText: '继续编辑', type: 'warning' })
    return true
  } catch { return false }
}
async function closeModelDialog(done) {
  if (!await canCloseModelDialog()) return
  if (typeof done === 'function') done()
  else dialogVisible.value = false
}
onBeforeRouteLeave(async () => {
  if (!dialogVisible.value) return true
  if (!await canCloseModelDialog()) return false
  dialogVisible.value = false
  return true
})

let seriesLoadRequest = 0
const loadSeries = async () => {
  const request = ++seriesLoadRequest
  try {
    const res = await getSeriesList()
    if (request !== seriesLoadRequest || !pageActive) return
    seriesList.value = res.items || []
    await loadData()
  } catch (error) {
    console.error('加载系列失败:', error)
  }
}

let loadRequest = 0
const loadData = async () => {
  const request = ++loadRequest
  const isCurrent = () => request === loadRequest
  clearModelDrag()
  loading.value = true; loadError.value = ''; catalog.value = []; sharedGroups.value = {}
  try {
    const [models, groups] = await Promise.all([
      loadCompleteModelCatalog(params => getModels(null, { ...params, include_disabled: showDisabled.value }), isCurrent), getSubseries()
    ])
    if (!isCurrent() || !models) return
    sharedGroups.value = groups
    catalog.value = orderModelCatalog([...applySharedMemberships(new Map(models.map(model => [model.id, model])), groups.groups).values()], savedRowOrder.value)
    if (!currentGroup.value) selectedGroup.value = 'all'
    currentPage.value = Math.min(currentPage.value, Math.max(1, Math.ceil(total.value / pageSize.value)))
  } catch (error) {
    if (isCurrent()) loadError.value = error.response?.data?.detail || error.message || '加载失败，请重试'
  } finally { if (isCurrent()) loading.value = false }
}

const getStatusType = (status) => {
  const types = {
    '生产中': 'success',
    '研发中': 'warning',
    '停产': 'danger'
  }
  return types[status] || 'info'
}

const handleCreate = () => {
  editingId.value = null
  form.series_id = null
  form.name = ''
  form.description = ''
  form.status = '生产中'
  form.sort_order = 0
  savedSubseries.value = []
  selectedSubseries.value = []
  savedModel.value = modelFormSnapshot()
  savedModelName.value = form.name
  dialogVisible.value = true
}

const handleEdit = (row) => {
  editingId.value = row.id
  form.series_id = row.series_id
  form.name = row.name
  form.description = row.description || ''
  form.status = row.status || '生产中'
  form.sort_order = row.sort_order || 0
  savedSubseries.value = [...(row.sub_series || [])]
  selectedSubseries.value = [...savedSubseries.value]
  savedModel.value = modelFormSnapshot()
  savedModelName.value = form.name
  dialogVisible.value = true
}

const handleSave = async () => {
  if (saving.value) return
  if (!editingId.value && !form.series_id) { ElMessage.warning('请选择所属系列'); return }
  if (!form.name.trim()) { ElMessage.warning('请输入型号名称'); return }
  if (editingId.value && subseriesDirty.value && form.name.trim() !== savedModelName.value.trim()) {
    ElMessage.warning('型号名称和所属子系列请分开保存')
    return
  }

  saving.value = true
  let groupsSaved = false
  try {
    if (editingId.value) {
      if (subseriesDirty.value) {
        const latest = await getSubseries()
        const payload = editModelSubseriesPayload(latest, editingId.value, savedSubseries.value, selectedSubseries.value)
        const saved = payload ? await saveSubseries(payload) : latest
        savedSubseries.value = modelSubseriesMemberships(saved, editingId.value)
        selectedSubseries.value = [...savedSubseries.value]
        groupsSaved = true
      }
      if (modelFormSnapshot() !== savedModel.value) await updateModel(editingId.value, modelFields())
      ElMessage.success('更新成功')
    } else {
      await createModel({ series_id: form.series_id, ...modelFields() })
      ElMessage.success('创建成功')
    }
    dialogVisible.value = false
    await loadData()
  } catch (error) {
    const detail = error.response?.data?.detail || error.message || '保存失败'
    if (groupsSaved) {
      ElMessage.error(`子系列已同步，型号资料未保存：${detail}`)
      await loadData()
    } else {
      ElMessage.error(detail)
      if (subseriesDirty.value) await loadData()
    }
  } finally {
    saving.value = false
  }
}

const changingModelId = ref(null)
const handleToggleEnabled = async (row) => {
  if (changingModelId.value !== null) return
  changingModelId.value = row.id
  const enabled = row.is_enabled === false
  const action = enabled ? '启用' : '停用'
  try {
    await ElMessageBox.confirm(
      `确认${action}型号 "${row.display_name || row.name}"（${seriesList.value.find(series => series.id === row.series_id)?.name || row.series_id}）？${enabled ? '启用后将在配置管理中显示。' : '停用后默认不显示，保留全部配置和历史版本，历史查看与回滚不受影响。'}`,
      `确认${action}`,
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )

    await setModelEnabled(row.id, enabled)
    ElMessage.success(`已${action}`)
    await loadData()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') {
      ElMessage.error(error.response?.data?.detail || `${action}失败`)
    }
  } finally {
    changingModelId.value = null
  }
}

let initialized = false
onMounted(async () => {
  window.addEventListener('beforeunload', beforeModelDialogUnload)
  await loadSeries()
  initialized = true
  openRequestedEditor()
})
onUnmounted(() => window.removeEventListener('beforeunload', beforeModelDialogUnload))
onActivated(() => { pageActive = true; if (initialized) { loadSeries(); openRequestedEditor() } })
onDeactivated(() => { clearModelDrag(); pageActive = false; editorRequest.invalidate(); ++loadRequest; ++seriesLoadRequest; loading.value = false })
</script>

<style scoped>
.models-card > :deep(.el-card__header) { padding: 12px 16px; }
.models-card { box-sizing: border-box; height: 100%; display: flex; flex-direction: column; }
.models-card > :deep(.el-card__body) { padding: 16px; flex: 1; min-height: 0; display: flex; flex-direction: column; }
.model-workspace { display: flex; gap: 16px; min-width: 0; min-height: 0; flex: 1; align-items: stretch; }
.group-navigation { width: 256px; flex-shrink: 0; border: 1px solid var(--el-border-color-light); border-radius: 4px; overflow: hidden; display: flex; flex-direction: column; }
.group-navigation-header { display: flex; justify-content: space-between; align-items: center; padding: 10px 12px; background: var(--el-fill-color-light); border-bottom: 1px solid var(--el-border-color-lighter); font-size: 13px; font-weight: 600; color: var(--el-text-color-primary); }
.group-info { color: var(--el-text-color-placeholder); font-size: 14px; }
.group-navigation :deep(.el-tree) { padding: 6px; flex: 1; min-height: 0; overflow: auto; font-size: 13px; }
.group-node { display: flex; gap: 7px; align-items: center; width: 100%; min-width: 0; padding: 3px 8px 3px 0; }
.group-node-label { white-space: normal; overflow-wrap: anywhere; line-height: 20px; flex: 1; }
.group-node-icon { color: var(--el-text-color-placeholder); flex-shrink: 0; font-size: 14px; }
.group-combination .group-node-label { font-weight: 500; }
.group-count { flex-shrink: 0; min-width: 22px; padding: 0 5px; border-radius: 3px; text-align: center; font-size: 11px; line-height: 18px; color: var(--el-text-color-secondary); background: var(--el-fill-color-light); font-variant-numeric: tabular-nums; }
.group-navigation :deep(.el-tree-node__content) { height: auto; min-height: 34px; margin: 2px 0; border-radius: 3px; border-left: 2px solid transparent; }
.group-navigation :deep(.el-tree-node.is-current > .el-tree-node__content) { background: var(--el-color-primary-light-9); border-left-color: var(--el-color-primary); color: var(--el-color-primary); }
.group-navigation :deep(.el-tree-node.is-current > .el-tree-node__content) .group-node-icon,
.group-navigation :deep(.el-tree-node.is-current > .el-tree-node__content) .group-count { color: var(--el-color-primary); }
.group-navigation :deep(.el-tree-node.is-current > .el-tree-node__content) .group-count { background: var(--el-color-primary-light-8); }
.model-results { min-width: 0; min-height: 0; flex: 1; display: flex; flex-direction: column; }
.model-table-area { flex: 1; min-height: 180px; }
.model-toolbar { display: flex; flex-wrap: wrap; gap: 8px; min-height: 32px; flex-shrink: 0; margin-bottom: 12px; align-items: center; font-size: 13px; }
.model-search { width: 320px; max-width: 45%; }
.model-toolbar > .el-button:not(.add-members) { margin-left: auto; }
.model-result-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; color: var(--el-text-color-primary); font-weight: 500; }
.model-result-count { color: var(--el-text-color-secondary); font-size: 12px; font-weight: 400; }
@media (max-width: 900px) { .model-workspace { flex-direction: column; } .group-navigation { width: 100%; max-height: 220px; flex-shrink: 0; } .group-navigation :deep(.el-tree) { max-height: 160px; } .model-toolbar { flex-wrap: wrap; } .model-search { flex: 1; min-width: 150px; max-width: 100%; } .card-header { flex-wrap: wrap; gap: 12px; } .header-actions { flex-wrap: wrap; } .model-results { width: 100%; } }
.model-row-drag { display: inline-block; cursor: grab; color: var(--el-text-color-placeholder); padding: 2px 4px; }
.model-results :deep(.model-drop-target td) { box-shadow: inset 0 2px 0 var(--el-color-primary); }
.models-page {
  height: 100%;
  min-height: 400px;
  padding: 0;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-actions {
  display: flex;
  gap: 12px;
}

.model-results :deep(.model-actions .cell) { display: flex; align-items: center; gap: 5px; flex-wrap: nowrap; }
.model-results :deep(.model-actions .el-button + .el-button) { margin-left: 0; }
.registration-mappings { display: flex; flex-wrap: wrap; gap: 6px; }
.unmapped-registration { color: #94a3b8; font-size: 12px; }

.pagination-wrapper {
  flex-shrink: 0;
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}
</style>
