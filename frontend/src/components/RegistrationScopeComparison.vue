<template>
  <section v-loading="loading" aria-label="注册范围变更">
    <div class="comparison-controls">
      <el-select v-model="baselineId" filterable aria-label="变更前" placeholder="选择变更前记录">
        <el-option v-for="scope in scopes" :key="scope.version_id" :value="scope.version_id"
          :label="registrationScopeLabel(scope)" :disabled="scope.version_id === targetId" />
      </el-select>
      <el-select v-model="targetId" filterable aria-label="变更后" placeholder="选择变更后记录">
        <el-option v-for="scope in scopes" :key="scope.version_id" :value="scope.version_id"
          :label="registrationScopeLabel(scope)" :disabled="scope.version_id === baselineId" />
      </el-select>
      <el-button @click="swap">互换</el-button>
    </div>
    <div v-if="baseline && target" class="comparison-metadata">
      <el-tag v-if="baseline.package_id !== target.package_id" type="warning" effect="plain">
        跨证范围对比 · 承接关系待确认
      </el-tag>
      <el-tag v-else type="info" effect="plain">同证版本对比</el-tag>
      <template v-for="(scope, index) in [baseline, target]" :key="scope.version_id">
        <el-link :href="getRegistrationCertificateUrl(scope.version_id)" target="_blank" rel="noopener">
          {{ index === 0 ? '变更前证书' : '变更后证书' }}
        </el-link>
        <el-link v-if="scope.source_document_id" :href="getKnowledgeDocumentPreviewUrl(scope.source_document_id)"
          target="_blank" rel="noopener">
          {{ index === 0 ? '变更前差异表' : '变更后差异表' }}
        </el-link>
      </template>
    </div>
    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false">
      <el-button link type="primary" @click="retry++">重试</el-button>
    </el-alert>
    <template v-if="result">
      <div class="comparison-metadata">
        <strong>已注册探头 {{ result.registeredBefore }} → {{ result.registeredAfter }}</strong>
        <span v-for="(label, key) in changeLabels" :key="key">{{ label }} {{ totals[key] }}</span>
        <span v-if="channelChange">通道数 {{ baseline.channel_count }} → {{ target.channel_count }}</span>
      </div>
      <el-table :data="result.changes" row-key="key" border max-height="min(55vh, 480px)"
        empty-text="探头范围和注册状态无差异" data-table-id="registration-model-scope-comparison">
        <el-table-column prop="probe" label="探头型号" min-width="150" show-overflow-tooltip />
        <el-table-column label="变更前" min-width="120">
          <template #default="{ row }">{{ statusLabel(row.before) }}</template>
        </el-table-column>
        <el-table-column label="变更后" min-width="120">
          <template #default="{ row }">{{ statusLabel(row.after) }}</template>
        </el-table-column>
        <el-table-column label="变化" min-width="120">
          <template #default="{ row }">{{ changeLabels[row.change] }}</template>
        </el-table-column>
      </el-table>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { getKnowledgeDocumentPreviewUrl, getRegistrationCertificateUrl, getRegistrationModelProbes } from '../api/data'
import { compareRegistrationScopeProbes, registrationScopeLabel } from '../utils/registrationScopeComparison'

const props = defineProps({
  scopes: { type: Array, required: true },
  selectedId: { type: Number, required: true }
})
const targetId = ref(props.selectedId)
const current = props.scopes.find(scope => scope.version_id === props.selectedId)
const alternatives = props.scopes.filter(scope => scope.version_id !== props.selectedId)
const baselineId = ref(alternatives.find(scope =>
  scope.package_id === current?.package_id && scope.version_no < current?.version_no
)?.version_id ?? alternatives[0]?.version_id)
const baseline = computed(() => props.scopes.find(scope => scope.version_id === baselineId.value))
const target = computed(() => props.scopes.find(scope => scope.version_id === targetId.value))
const channelChange = computed(() => baseline.value?.channel_count != null
  && target.value?.channel_count != null && baseline.value.channel_count !== target.value.channel_count)
const result = ref(null)
const error = ref('')
const loading = ref(false)
const retry = ref(0)
const changeLabels = { added: '新增所列探头', removed: '移出所列探头', status: '注册状态变化' }
const totals = computed(() => (result.value?.changes || []).reduce((counts, { change }) => {
  counts[change]++
  return counts
}, { added: 0, removed: 0, status: 0 }))
const statusLabel = status => ({ registered: '已注册', unregistered: '未注册' }[status] || '资料未列出')
const swap = () => { [baselineId.value, targetId.value] = [targetId.value, baselineId.value] }

watch([baselineId, targetId, retry], async ([before, after], _, onCleanup) => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  result.value = null
  error.value = ''
  loading.value = Boolean(baseline.value && target.value && before !== after)
  if (!loading.value) return
  try {
    const options = { includeHistory: true, signal: controller.signal }
    const readScope = scope => scope.registration_model_id
      ? getRegistrationModelProbes(scope.registration_model_id, options)
      : { items: [] }
    const [oldScope, newScope] = await Promise.all([
      readScope(baseline.value), readScope(target.value)
    ])
    if (controller.signal.aborted) return
    result.value = compareRegistrationScopeProbes(oldScope.items, newScope.items)
  } catch {
    if (!controller.signal.aborted) error.value = '注册范围加载失败，暂无法判定差异'
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}, { immediate: true })
</script>

<style scoped>
.comparison-controls, .comparison-metadata { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-bottom: 12px; }
.comparison-controls .el-select { flex: 1 1 290px; min-width: 0; }
.comparison-metadata { color: var(--el-text-color-secondary); font-size: 13px; }
</style>
