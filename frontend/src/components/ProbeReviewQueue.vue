<template>
  <el-dialog :model-value="modelValue" :title="mapping ? '匹配总集单元格' : '现状待核对'" width="min(1080px, 94vw)" @update:model-value="$emit('update:modelValue',$event)" @closed="reset">
    <template v-if="mapping">
      <p><strong>{{ mapping.probe }} · {{ featureName(mapping) }}</strong></p>
      <p>{{ mapping.reason }}</p><p class="evidence">{{ mapping.source }}　{{ mapping.evidence }}</p>
      <el-form label-position="top">
        <el-form-item label="具体探头物料"><el-select v-model="materialKey" filterable placeholder="选择具体探头变体和 IPN" style="width:100%"><el-option v-for="m in materialOptions" :key="m.key" :value="m.key" :label="m.label" /></el-select></el-form-item>
        <el-form-item label="对应功能"><el-select v-model="selectedFeature" filterable :disabled="Boolean(knownFeature(mapping))"><el-option v-for="f in catalog.features" :key="f.id" :value="f.id" :label="f.name" /></el-select></el-form-item>
      </el-form>
    </template>
    <ProbeDataTable v-else :rows="rows" :columns="columns" table-id="workspace-current-review" :page-size="35" :height="tableHeight" :actions-width="100" auto-apply-filters group-tools>
      <template #toolbar>
        <el-select v-model="category" size="small" aria-label="待核对类别" style="width:150px">
          <el-option value="" :label="'全部（'+items.length+'）'" />
          <el-option v-for="(label,key) in reviewCategories" :key="key" :value="key" :label="label+'（'+items.filter(i=>i.category===key).length+'）'" />
        </el-select>
        <el-input v-model="search" clearable size="small" placeholder="探头 / IPN / 功能 / 原文" aria-label="搜索待核对项" style="width:210px" />
      </template>
      <template #actions="{row}"><el-button size="small" type="primary" link @click="open(row)">{{ needsMapping(row) ? '匹配并核对' : '定位并核对' }}</el-button></template>
    </ProbeDataTable>
    <template v-if="mapping" #footer>
      <el-button @click="mapping=null">返回清单</el-button>
      <el-button type="primary" :disabled="!materialKey || !selectedFeature" @click="locate(mapping,materialOptions.find(m=>m.key===materialKey),selectedFeature)">定位并核对</el-button>
    </template>
  </el-dialog>
</template>
<script setup>
import {computed, ref} from 'vue'
import {ElMessage} from 'element-plus'
import ProbeDataTable from './ProbeDataTable.vue'
import {reviewCategories,reviewMaterialOptions,reviewTargets} from '../utils/probeReview'
import {probeRuleKey} from '../utils/probeWorkspace'

const props=defineProps({modelValue:Boolean,document:{type:Object,required:true},catalog:{type:Object,required:true},tableHeight:Number})
const emit=defineEmits(['update:modelValue','open-cell'])
const items=computed(()=>props.document.review_items||[])
const category=ref(''),search=ref(''),mapping=ref(null),materialKey=ref(''),selectedFeature=ref(null)
const featureMap=computed(()=>new Map(props.catalog.features.map(f=>[f.id,f])))
const knownFeature=item=>featureMap.value.get(item.feature_id)
const featureName=item=>knownFeature(item)?.name || item.feature || '功能待匹配'
const rowKeys=computed(()=>new Set(props.document.rows.map(probeRuleKey)))
const variantIpns = computed(() => new Map(props.catalog.variants.map(variant => [variant.id, variant.ipn])))
function reviewIpns(item) {
  return [...new Set(item.keys.map(key => variantIpns.value.get(Number(key.split(':')[1]))).filter(Boolean))].join('、')
}
const needsMapping=item=>item.category==='material'||!item.keys.length||!knownFeature(item)||item.keys.some(k=>!rowKeys.value.has(k))
const materialOptions=computed(()=>reviewMaterialOptions(props.document,props.catalog))
const rows=computed(()=>{
  const q=search.value.trim().toLowerCase()
  return items.value.filter(i=>!category.value||i.category===category.value)
    .map(i=>({...i,categoryLabel:reviewCategories[i.category],featureName:featureName(i),ipn:reviewIpns(i)}))
    .filter(i=>!q||[i.probe,i.ipn,i.featureName,i.source,i.reason,i.evidence].some(s=>s?.toLowerCase().includes(q)))
})
const columns=[
  {key:'probe',label:'探头',width:130,fixed:true},{key:'featureName',label:'功能',width:160,fixed:true},
  {key:'ipn',label:'IPN',width:100},{key:'categoryLabel',label:'类别',width:100},{key:'reason',label:'待核对原因',width:230},
  {key:'source',label:'来源',width:220},{key:'evidence',label:'原文',width:280},
].map(c=>({...c,visible:true}))

function reset(){mapping.value=null;materialKey.value='';selectedFeature.value=null}
function open(item){
  if(!needsMapping(item)){locate(item,null,item.feature_id);return}
  mapping.value=item;materialKey.value='';selectedFeature.value=knownFeature(item)?.id||null
}
function locate(item,material,featureId){
  try{
    const target=reviewTargets(props.document,props.catalog,item,material,featureId)
    const row=target.cell.records[0], variant=props.catalog.variants.find(v=>v.id===row.variant_id)
    const materialLabel=material?.label || [variant?.internal_model||item.probe,variant?.ipn&&'IPN '+variant.ipn].filter(Boolean).join(' · ')
    reset()
    emit('open-cell',{...target,item,materialLabel,featureLabel:featureMap.value.get(featureId)?.name})
    emit('update:modelValue',false)
  }catch(error){ElMessage.error(error.message)}
}
</script>
<style scoped>.evidence{white-space:pre-wrap;overflow-wrap:anywhere;color:var(--el-text-color-secondary)}</style>
