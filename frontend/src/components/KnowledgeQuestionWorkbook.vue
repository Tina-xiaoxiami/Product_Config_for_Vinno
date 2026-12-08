<template>
  <el-button size="small" :loading="exporting" :disabled="!filters" @click="download">导出 Excel</el-button>
  <el-button size="small" @click="visible = true">导入 Excel</el-button>
  <el-dialog v-model="visible" title="导入问答 Excel" width="min(1040px, calc(100vw - 32px))"
    :before-close="close" :close-on-click-modal="false" :close-on-press-escape="!saving" destroy-on-close @closed="reset">
    <div class="workbook-toolbar">
      <label class="workbook-file">
        <span>选择工作簿</span>
        <input type="file" aria-label="选择问答工作簿" accept=".xlsx" :disabled="saving" @change="preview" />
      </label>
      <span v-if="reading" role="status">正在预览…</span>
      <span v-if="report" aria-live="polite">
        {{ Object.entries(report.counts).map(([key, count]) => `${labels[key]} ${count}`).join(' · ') }}
      </span>
    </div>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table v-if="report" :data="report.rows" border size="small" row-key="key" max-height="440" aria-label="问答导入预览">
      <el-table-column type="expand" width="36">
        <template #default="{ row }">
          <div class="workbook-details">
            <template v-if="row.previous_question !== undefined">
              <strong>原问题</strong><span>{{ row.previous_question }}</span>
              <strong>原答案</strong><pre>{{ row.previous_answer || '空白' }}</pre>
            </template>
            <strong>导入问题</strong><span>{{ row.question }}</span>
            <strong>导入答案</strong><pre>{{ row.answer || '空白' }}</pre>
            <template v-if="row.scope">
              <strong>适用范围</strong><span>{{ knowledgeScopeLabel(row.scope) || '待核实' }}</span>
            </template>
            <template v-if="row.missing_material">
              <strong>缺件</strong><span>{{ row.missing_material }}</span>
            </template>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="位置" min-width="128">
        <template #default="{ row }">{{ row.sheet }} · {{ row.row }}</template>
      </el-table-column>
      <el-table-column label="ID" prop="question_id" width="72" />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">{{ labels[row.status] }}</template>
      </el-table-column>
      <el-table-column label="问题" prop="question" min-width="215" show-overflow-tooltip />
      <el-table-column label="说明" prop="message" min-width="230" />
    </el-table>
    <p v-if="report && (report.counts.conflict || report.counts.invalid)" class="workbook-note">修正冲突或无效行后重新选择文件。</p>
    <template #footer>
      <el-button size="small" :disabled="saving" @click="close()">取消</el-button>
      <el-button size="small" type="primary" :disabled="!report?.can_apply || reading" :loading="saving" @click="save">确认保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { knowledgeScopeLabel } from '../utils/knowledgeQueryScope'
import { downloadQuestionWorkbook, previewQuestionWorkbook, saveQuestionWorkbook } from '../api/knowledgeWorkbook'

const props = defineProps({ filters: Object })
const emit = defineEmits(['saved'])
const labels = { new: '新增', update: '修改', unchanged: '未改动', conflict: '冲突', invalid: '无效' }
const exporting = ref(false)
const visible = ref(false)
const reading = ref(false)
const saving = ref(false)
const report = ref(null)
const error = ref('')
let file
let requestId = 0
let input

async function download() {
  exporting.value = true
  try {
    const blob = await downloadQuestionWorkbook(props.filters)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '知识库问答与批量提问.xlsx'
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch {
    ElMessage.error('导出失败，请检查筛选范围后重试')
  } finally {
    exporting.value = false
  }
}

async function preview(event) {
  input = event.target
  file = input.files[0]
  const id = ++requestId
  report.value = null
  error.value = ''
  reading.value = Boolean(file)
  if (!file) return
  try {
    const result = await previewQuestionWorkbook(file)
    if (id !== requestId) return
    report.value = { ...result, rows: result.rows.map(row => ({ ...row, key: `${row.sheet}:${row.row}` })) }
  } catch (failure) {
    if (id === requestId) error.value = failure.response?.data?.detail || '无法预览工作簿'
  } finally {
    if (id === requestId) reading.value = false
  }
}

async function save() {
  if (saving.value || !report.value?.can_apply) return
  saving.value = true
  try {
    const result = await saveQuestionWorkbook(file, report.value.fingerprint)
    ElMessage.success(`已保存 ${result.saved} 条，草稿可在问答页继续核对`)
    reset()
    visible.value = false
    emit('saved')
  } catch (failure) {
    error.value = failure.response?.data?.detail || '保存失败，请重新预览'
    if (failure.response?.status === 409) report.value = null
    if (input) input.value = ''
  } finally {
    saving.value = false
  }
}

function reset() {
  ++requestId
  file = undefined
  input = undefined
  report.value = null
  error.value = ''
  reading.value = false
}

async function close(done) {
  if (saving.value) return
  if (report.value?.can_apply) {
    try {
      await ElMessageBox.confirm('本次预览尚未保存，是否关闭？', '关闭预览', {
        confirmButtonText: '关闭', cancelButtonText: '继续查看', type: 'warning'
      })
    } catch { return }
  }
  reset()
  if (typeof done === 'function') done()
  else visible.value = false
}
</script>

<style scoped>
.workbook-toolbar, .workbook-file { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.workbook-toolbar { margin-bottom: 10px; font-size: 12px; }
.workbook-details { padding: 8px 14px; display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 6px; }
.workbook-details pre { margin: 0; font: inherit; white-space: pre-wrap; overflow-wrap: anywhere; }
.workbook-note { margin: 8px 0 0; color: var(--el-color-warning-dark-2); }
</style>
