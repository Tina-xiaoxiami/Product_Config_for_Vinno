<template>
  <el-dialog :model-value="true" title="原表现状导入预览" width="min(1200px, 95vw)" :before-close="close" destroy-on-close>
    <p class="summary">{{ preview.sheet }} · {{ counts.update }} 项可填入 · {{ counts.review }} 项可加入待核对 · {{ counts.skip }} 项保留原值</p>
    <ProbeDataTable table-id="probe-history-import" :rows="rows" :columns="columns" :height="420" :page-size="50"
      auto-apply-filters @filtered="filtered = $event">
      <template #toolbar>
        <el-button size="small" @click="selectFiltered('update')">选中筛选内可填项</el-button>
        <el-button size="small" @click="selectFiltered('review')">选中筛选内待核对项</el-button>
        <el-button size="small" :disabled="!selected.size" @click="selected = new Set()">清空勾选</el-button>
      </template>
      <template #cell="{ row, column }">
        <el-checkbox v-if="column.key === 'choose'" :model-value="selected.has(row.cell)"
          :disabled="busy || row.action === 'skip'" :aria-label="'选择 ' + row.cell" @change="checked => toggle(row.cell, checked)" />
        <span v-else>{{ row[column.key] }}</span>
      </template>
    </ProbeDataTable>
    <template #footer>
      <el-button :disabled="busy" @click="close()">取消</el-button>
      <el-button type="primary" :disabled="!selected.size || busy" :loading="busy" @click="$emit('apply', [...selected])">保存所选 {{ selected.size }} 项到草稿</el-button>
    </template>
  </el-dialog>
</template>
<script setup>
import { computed, ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import ProbeDataTable from './ProbeDataTable.vue'
import { probeStatusLabel } from '../utils/probeWorkspace'

const props = defineProps({preview: {type:Object, required:true}, busy:Boolean})
const emit = defineEmits(['cancel', 'apply'])
const filtered = ref([]), selected = ref(new Set())
const actionLabels = {update:'填入现状', review:'加入待核对', skip:'保留原值'}
const counts = computed(() => props.preview.rows.reduce((acc, row) => {acc[row.action]++; return acc}, {update:0, review:0, skip:0}))
function displayRule(rule) {
  if (!rule) return '待确认'
  return [probeStatusLabel(rule.current_status), ...[
    ['仅',rule.current_includes], ['排除',rule.current_excludes], ['招标',rule.current_tender]
  ].filter(([,v]) => v?.length).map(([label,v]) => label + ' ' + v.join('、'))].join(' · ')
}
const rows = computed(() => props.preview.rows.map(row => ({
  ...row, action_label:actionLabels[row.action], current_label:row.existing.map(displayRule).join(' / ') || '未匹配',
  proposed:displayRule(row.rule), original:row.raw || '（空白）'
})))
const columns = [
  {key:'choose',label:'勾选',width:58,fixed:true,filter:false}, {key:'cell',label:'原表格号',width:82,fixed:true},
  {key:'source_probe',label:'原表探头',width:155,fixed:true}, {key:'ipn',label:'匹配物料 IPN',width:130},
  {key:'feature',label:'功能',width:130}, {key:'original',label:'原文',width:155}, {key:'font',label:'字体颜色',width:104},
  {key:'header',label:'原表列说明',width:180}, {key:'version',label:'原表版本',width:110},
  {key:'current_label',label:'已有现状',width:100}, {key:'proposed',label:'识别结果',width:200},
  {key:'action_label',label:'处理方式',width:120}, {key:'reason',label:'判断依据',width:245},
].map(column => ({ visible:true, fixed:false, ...column }))
function toggle(cell, checked) {
  const next = new Set(selected.value)
  if (checked) next.add(cell)
  else next.delete(cell)
  selected.value = next
}
function selectFiltered(action) {
  selected.value = new Set([...selected.value, ...filtered.value.filter(row => row.action === action).map(row => row.cell)])
}
async function close(done) {
  if (props.busy) return
  if (selected.value.size) {
    try {await ElMessageBox.confirm('放弃本次勾选并关闭原表预览？','原表预览',{type:'warning'})}
    catch {return}
  }
  if (typeof done === 'function') done()
  emit('cancel')
}
</script>
<style scoped>
.summary { margin: 0 0 8px; font-size: 13px; color: #475569; }
</style>
