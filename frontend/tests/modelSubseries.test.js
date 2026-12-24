import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computed, ref, watch } from 'vue'
import { buildModelSelectionTree, filterModelSelectionTree, primaryModelOccurrences } from '../src/utils/modelSelectionTree.js'
const source=readFileSync(new URL('../src/views/Config.vue',import.meta.url),'utf8')
test('model selector uses shared subseries while matrix retains series grouping',()=>{
  assert.match(source,/v-for="group in section.groups"[\s\S]*?:key="group.key"/)
  assert.match(source,/sub_series: m.sub_series \|\| \[\]/)
  assert.match(source,/其他机型/)
  assert.match(source,/toggleModelTreeSelection/)
})
function app(modelGroups=[{seriesId:6,seriesName:'Tulip-China',models:[{id:40,name:'科研URM',sub_series:['URM']},{id:42,name:'旗舰',sub_series:['非URM']},{id:43,name:'9L',sub_series:[]}]}]){
 const selected=ref([99]); const ctx={ref,computed,watch,buildModelSelectionTree,filterModelSelectionTree,primaryModelOccurrences, modelGroups:ref(modelGroups),modelFilterText:ref(''),tempSelectedModels:selected,applyingModelGroup:ref(false),reviewInteractionLocked:ref(false),applyModelSelection(){}}
 const start=source.indexOf('const modelSubseriesProblems =');const end=source.indexOf('// 根据 modelId',start)
 return {...ctx,...new Function(...Object.keys(ctx),source.slice(start,end)+';return {modelTreeSelectionState,modelTreeSelectionLabel,modelTreeSelectionAction,modelSelectionGroups,filteredModelGroups,matchingSelectableModelIds,modelSubseriesDefinition,modelSelectionTree,filteredModelTree,primaryModelGroups,toggleModelTreeSelection,isModelGroupExpanded,toggleModelGroup,expandModelGroupsForKeyboard,toggleTreeModel}')(...Object.values(ctx))}
}
test('a full subseries toggles off and retains models outside the group',()=>{
 const a=app();assert.deepEqual(a.modelSelectionGroups.value.map(g=>g.models.map(m=>m.id)),[[40],[42],[43]])
 a.modelFilterText.value='URM';assert.equal(a.filteredModelGroups.value.length,2)
 a.toggleModelTreeSelection(a.modelSelectionGroups.value[0]);assert.deepEqual(a.tempSelectedModels.value,[99,40])
 a.toggleModelTreeSelection(a.modelSelectionGroups.value[0]);assert.deepEqual(a.tempSelectedModels.value,[99])
 a.reviewInteractionLocked.value=true;a.toggleModelTreeSelection(a.modelSelectionGroups.value[1]);assert.deepEqual(a.tempSelectedModels.value,[99])
})

test('model lists start collapsed, expand explicitly or for search and keyboard without changing selection',()=>{
 const a=app(),group=a.modelSelectionGroups.value[0]
 assert.equal(a.isModelGroupExpanded(group),false)
 a.toggleModelGroup(group);assert.equal(a.isModelGroupExpanded(group),true)
 a.toggleModelGroup(group);assert.equal(a.isModelGroupExpanded(group),false)
 a.modelFilterText.value='科研';assert.equal(a.isModelGroupExpanded(group),true)
 a.modelFilterText.value='';assert.equal(a.isModelGroupExpanded(group),false)
 a.expandModelGroupsForKeyboard({key:'ArrowDown',target:{tagName:'INPUT'}})
 assert.ok(a.modelSelectionGroups.value.every(a.isModelGroupExpanded))
 assert.deepEqual(a.tempSelectedModels.value,[99])
})
test('keyboard navigation expands registered hidden choices before the select consumes the event',()=>{
 assert.match(source,/@keydown\.capture="expandModelGroupsForKeyboard"/)
 for (const key of ['Home','End','PageUp','PageDown']) {
  const a=app();a.expandModelGroupsForKeyboard({key,target:{tagName:'INPUT'}})
  assert.ok(a.modelSelectionGroups.value.every(a.isModelGroupExpanded))
 }
})


test('combination hierarchy retains overlap, standalone members and searchable ancestors', () => {
 const a=app()
 a.modelSubseriesDefinition.value={combinations:[{name:'科研组合',sub_series:['URM']},{name:'完整组合',sub_series:['URM','非URM']}]}
 const tree=a.modelSelectionTree.value
 assert.deepEqual(tree.map(section=>section.label),['科研组合','完整组合',undefined])
 assert.deepEqual(tree[2].groups[0].models.map(model=>model.id),[43])
 assert.equal(tree[0].groups[0].label,'Tulip-China / URM')
 a.modelFilterText.value='科研组合'
 assert.deepEqual(a.filteredModelGroups.value.flatMap(group=>group.models.map(model=>model.id)),[40])
 a.modelFilterText.value='旗舰'
 assert.equal(a.filteredModelTree.value.length,1)
 assert.equal(a.filteredModelTree.value[0].label,'完整组合')
})

test('overlapping branches register one option per model at a visible occurrence and share selection', () => {
 const a=app()
 a.modelSubseriesDefinition.value={combinations:[{name:'组合A',sub_series:['URM']},{name:'组合B',sub_series:['URM','非URM']}]}
 const [first,second]=a.modelSelectionTree.value
 assert.equal(a.primaryModelGroups.value.size,3)
 assert.equal(a.primaryModelGroups.value.get(40),first.groups[0].key)
 a.toggleModelGroup(second.groups[0])
 assert.equal(a.primaryModelGroups.value.get(40),second.groups[0].key)
 a.toggleModelTreeSelection(first.groups[0])
 assert.deepEqual(a.tempSelectedModels.value,[99,40])
 assert.equal(a.modelTreeSelectionLabel(second.groups[0]),'✓ 已全选')
 a.toggleModelTreeSelection(second.groups[0]);assert.deepEqual(a.tempSelectedModels.value,[99])
 assert.equal(a.modelTreeSelectionLabel(first.groups[0]),'')
 a.toggleTreeModel(40);assert.deepEqual(a.tempSelectedModels.value,[99,40])
 a.modelFilterText.value='组合A'
 assert.equal(a.primaryModelGroups.value.get(40),first.groups[0].key)
 a.modelFilterText.value='';a.expandModelGroupsForKeyboard({key:'ArrowDown',target:{tagName:'INPUT'}})
 assert.ok(a.modelSelectionTree.value.every(section=>!section.combination||a.isModelGroupExpanded(section)))
 assert.ok(a.filteredModelGroups.value.every(a.isModelGroupExpanded))
})

test('compact names are the collapse controls and duplicate models do not register duplicate options', () => {
 assert.doesNotMatch(source,/展开机型|收起机型/)
 assert.match(source,/class="model-tree-heading" :aria-expanded="isModelGroupExpanded\(group\)"[\s\S]*?@click.stop="toggleModelGroup\(group\)"/)
 assert.match(source,/<el-option v-else-if="primaryModelGroups.get\(m.id\) === group.key"/)
})


test('combination count counts subseries identities rather than parent-series buckets', () => {
 const groups=[{key:'china',label:'China / 常规',subseriesName:'常规',models:[{id:1,name:'5'}]}, {key:'oversea',label:'Oversea / 常规',subseriesName:'常规',models:[{id:2,name:'5'}]}]
 const [combination]=buildModelSelectionTree(groups,[{name:'跨系列组合',sub_series:['常规']}])
 assert.equal(combination.subseriesCount,1)
 assert.equal(combination.groups.length,2)
})


test('other models appear immediately beside combinations and can collapse independently', () => {
 const a=app([
  {seriesId:6,seriesName:'Tulip-China',models:[
   {id:40,name:'常规机型',sub_series:['国内']},{id:43,name:'6P 全身应用版',sub_series:[]}]},
  {seriesId:5,seriesName:'Tulip-Oversea',models:[
   {id:50,name:'海外常规',sub_series:['海外']},{id:51,name:'9E-IND',sub_series:[]}]}
 ])
 a.modelSubseriesDefinition.value={combinations:[
  {name:'国内组合',sub_series:['国内']},{name:'海外组合',sub_series:['海外']}
 ]}
 const [china,oversea,standalone]=a.filteredModelTree.value
 const [domestic,foreign]=standalone.groups
 assert.deepEqual(standalone.groups.map(g=>g.label),['Tulip-China / 其他机型','Tulip-Oversea / 其他机型'])
 assert.ok([china,oversea,domestic,foreign].every(a.isModelGroupExpanded))
 assert.equal(a.isModelGroupExpanded(china.groups[0]),false)
 assert.deepEqual(standalone.groups.flatMap(g=>g.models.map(m=>m.id)),[43,51])
 a.toggleModelGroup(domestic)
 assert.equal(a.isModelGroupExpanded(domestic),false)
 assert.equal(a.isModelGroupExpanded(foreign),true)
 a.modelFilterText.value='6P'
 assert.deepEqual(a.matchingSelectableModelIds.value,[43])
 assert.equal(a.isModelGroupExpanded(domestic),true)
 a.modelFilterText.value=''
 assert.equal(a.isModelGroupExpanded(domestic),false)
 a.toggleModelGroup(domestic)
 assert.equal(a.isModelGroupExpanded(domestic),true)
 assert.deepEqual(a.tempSelectedModels.value,[99])
})


test('a partial combination selects all and a full combination clears all its members across search', () => {
 const a=app()
 a.modelSubseriesDefinition.value={combinations:[{name:'全部',sub_series:['URM','非URM']}]}
 const section=a.modelSelectionTree.value[0]
 assert.equal(a.modelTreeSelectionLabel(section),'')
 assert.equal(a.modelTreeSelectionAction(section),'选中')
 a.toggleModelTreeSelection(section.groups[0])
 assert.equal(a.modelTreeSelectionLabel(section),'已选 1/2')
 assert.equal(a.modelTreeSelectionLabel(section.groups[0]),'✓ 已全选')
 assert.equal(a.modelTreeSelectionAction(section.groups[0]),'取消选中')
 assert.equal(a.modelTreeSelectionAction(section),'选中')
 a.modelFilterText.value='科研'
 const filtered=a.filteredModelTree.value[0]
 assert.deepEqual(a.modelTreeSelectionState(filtered).ids,[40,42])
 a.toggleModelTreeSelection(filtered)
 assert.deepEqual(a.tempSelectedModels.value,[99,40,42])
 assert.equal(a.modelTreeSelectionLabel(filtered),'✓ 已全选')
 assert.equal(a.modelTreeSelectionAction(filtered),'取消选中')
 a.toggleModelTreeSelection(filtered)
 assert.deepEqual(a.tempSelectedModels.value,[99])
 assert.equal(a.modelTreeSelectionLabel(filtered),'')
 a.toggleTreeModel(42)
 assert.equal(a.modelTreeSelectionLabel(filtered),'已选 1/2')
 a.reviewInteractionLocked.value=true
 a.toggleModelTreeSelection(filtered)
 assert.deepEqual(a.tempSelectedModels.value,[99,42])
})


test('the inline model-group action labels use the selection state for both levels', () => {
 assert.match(source,/modelTreeSelectionAction\(section\).*组合/)
 assert.match(source,/modelTreeSelectionAction\(group\).*子系列/)
 assert.match(source,/取消选中/)
})

const marketCatalog = {
  catalog: [
    { id: 1, name: 'VINNO 10', series_id: 10, series: 'Older-China' },
    { id: 2, name: 'VINNO 10', series_id: 20, series: 'Newer-Oversea' },
    { id: 3, name: 'VINNO 10 CE', series_id: 30, series: 'Earlier-Oversea' },
    { id: 4, name: 'VINNO 10P', series_id: 40, series: 'Newer-China' }
  ],
  groups: [
    { name: '国内常规', model_ids: [1] },
    { name: '海外常规', model_ids: [2, 3] },
    { name: '国内新增', model_ids: [4] }
  ]
}
const marketCombinations = [
  { name: '国内&海外', sub_series: ['国内常规', '海外常规'] },
  { name: '国内ALL', sub_series: ['国内常规', '国内新增'] }
]
const marketScope = [
  { key: JSON.stringify([10, '国内常规']), label: 'Older-China / 国内常规', subseriesName: '国内常规', subseries: true, models: [{ id: 1, name: 'VINNO 10' }] },
  { key: JSON.stringify([30, '海外常规']), label: 'Earlier-Oversea / 海外常规', subseriesName: '海外常规', subseries: true, models: [{ id: 3, name: 'VINNO 10 CE' }] }
]

test('a China-only scope hides cross-market combinations and keeps its subseries selectable', () => {
  const combinations = buildModelSelectionTree(marketScope.slice(0, 1), marketCombinations, marketCatalog)
  assert.deepEqual(combinations.map(section => section.label), ['国内ALL'])
  assert.equal(combinations[0].subseriesCount, 2)
  assert.deepEqual(combinations[0].groups.map(group => [group.subseriesName, group.unavailable]), [
    ['国内常规', false], ['国内新增', true]
  ])

  const noDomesticCombination = buildModelSelectionTree(marketScope.slice(0, 1), marketCombinations.slice(0, 1), marketCatalog)
  assert.equal(noDomesticCombination[0].key, 'standalone')
  assert.equal(noDomesticCombination[0].groups[0].subseriesName, '国内常规')
})

test('partial left-hand scope retains the real structure of a visible mixed combination', () => {
  const [mixed] = buildModelSelectionTree(marketScope, marketCombinations, marketCatalog)
  assert.equal(mixed.subseriesCount, 2)
  assert.deepEqual(mixed.groups.map(group => group.models.map(model => [model.id, model.unavailable])), [
    [[1, false]], [[2, true]], [[3, false]]
  ])
  const registered = primaryModelOccurrences([mixed], () => true)
  assert.deepEqual([...registered.keys()], [1, 3])
  const filtered = filterModelSelectionTree([mixed], 'Newer-Oversea')
  assert.deepEqual(filtered[0].groups[0].models.map(model => model.id), [2])
  assert.equal(filtered[0].groups[0].unavailable, true)
})


test('mixed selection status never treats unavailable models as selected', () => {
  const a=app([
    { seriesId: 10, seriesName: 'Older-China', models: [{ id:1, name:'VINNO 10', sub_series:['国内常规'] }] },
    { seriesId: 30, seriesName: 'Earlier-Oversea', models: [{ id:3, name:'VINNO 10 CE', sub_series:['海外常规'] }] }
  ])
  a.modelSubseriesDefinition.value={...marketCatalog, combinations:marketCombinations}
  a.modelFilterText.value='Newer-Oversea'
  const mixed=a.filteredModelTree.value[0]
  a.toggleModelTreeSelection(mixed.groups[0])
  assert.deepEqual(a.tempSelectedModels.value,[99])
  assert.deepEqual(a.matchingSelectableModelIds.value,[])

  a.toggleModelTreeSelection(mixed)
  assert.deepEqual(a.tempSelectedModels.value,[99,1,3])
  assert.equal(a.modelTreeSelectionLabel(mixed),'已选 2/3')
  assert.equal(a.modelTreeSelectionAction(mixed),'取消选中')
})

test('searching defaults to expansion but both combination and subseries can be closed and reopened', () => {
 const a=app()
 a.modelSubseriesDefinition.value={combinations:[{name:'科研组合',sub_series:['URM']}]}
 const [combo]=a.modelSelectionTree.value
 const [group]=combo.groups
 a.toggleModelGroup(combo)
 assert.equal(a.isModelGroupExpanded(combo),false)
 assert.equal(a.isModelGroupExpanded(group),false)

 a.modelFilterText.value='科研'
 assert.equal(a.isModelGroupExpanded(combo),true)
 assert.equal(a.isModelGroupExpanded(group),true)

 for (const node of [group,combo]) {
  a.toggleModelGroup(node)
  assert.equal(a.isModelGroupExpanded(node),false)
  a.toggleModelGroup(node)
  assert.equal(a.isModelGroupExpanded(node),true)
 }
 a.modelFilterText.value=''
 assert.equal(a.isModelGroupExpanded(combo),false)
 assert.equal(a.isModelGroupExpanded(group),false)
 assert.deepEqual(a.tempSelectedModels.value,[99])
})

test('new searches and keyboard navigation reopen matches without changing browsing expansion', () => {
 const a=app()
 const group=a.modelSelectionGroups.value[0]
 a.modelFilterText.value='URM'
 a.toggleModelGroup(group)
 assert.equal(a.isModelGroupExpanded(group),false)
 a.modelFilterText.value='科研'
 assert.equal(a.isModelGroupExpanded(group),true)
 a.toggleModelGroup(group)
 a.expandModelGroupsForKeyboard({key:'ArrowDown',target:{tagName:'INPUT'}})
 assert.equal(a.isModelGroupExpanded(group),true)
 a.modelFilterText.value=''
 assert.equal(a.isModelGroupExpanded(group),false)
})

test('group headings are always available without searching', () => {
 assert.match(source,/<div v-for="group in section.groups" :key="group.key">/)
 assert.doesNotMatch(source,/group\.searchOnly/)
 assert.ok(!source.includes(':aria-disabled="!!modelFilterText.trim()"'))
})

test('model picker batches shortcut and manual edits, skips unchanged closes and supports closed tag removal', async () => {
 const selectedModels=ref([1]),tempSelectedModels=ref([]),currentPage=ref(3)
 const frames=[]
 const ctx={selectedModels,tempSelectedModels,currentPage,loadModelCombinations(){},
  pickerLoadingText:ref(''),applyingPicker:computed(()=>Boolean(ctx.pickerLoadingText.value)),configReady:ref(true),configPageRef:ref({}),
  nextTick:async()=>{},requestAnimationFrame:fn=>{frames.push([ctx.applyingPicker.value,updates]);fn()},
  allModelsMap:ref(new Map([[1,{}],[2,{}],[3,{}]])),modelFilterText:ref('A'),matchingSelectableModelIds:ref([2,3])}
 const code=source.slice(source.indexOf('let modelDropdownOpen ='),source.indexOf('const createDeferredPicker ='))
 const picker=new Function(...Object.keys(ctx),code+';return {onModelDropdownVisibleChange,applyModelSelection,selectAllModels,clearAllModels,invertModelSelection,selectMatchingModels}')(...Object.values(ctx))
 let updates=0
 watch(selectedModels,()=>updates++,{flush:'sync'})
 picker.onModelDropdownVisibleChange(true)
 picker.selectAllModels()
 picker.invertModelSelection()
 picker.selectMatchingModels()
 picker.applyModelSelection()
 assert.deepEqual(tempSelectedModels.value,[2,3])
 assert.equal(updates,0)
 assert.equal(currentPage.value,3)
 const closing=picker.onModelDropdownVisibleChange(false)
 assert.equal(ctx.applyingPicker.value,true)
 assert.equal(updates,0)
 await closing
 assert.deepEqual(frames,[[true,0],[true,0],[true,1],[true,1]])
 assert.equal(ctx.applyingPicker.value,false)
 assert.deepEqual(selectedModels.value,[2,3])
 assert.equal(updates,1)
 assert.equal(currentPage.value,1)
 currentPage.value=4
 picker.onModelDropdownVisibleChange(true)
 picker.clearAllModels()
 picker.selectMatchingModels()
 await picker.onModelDropdownVisibleChange(false)
 assert.equal(frames.length,4)
 assert.equal(updates,1)
 assert.equal(currentPage.value,4)
 tempSelectedModels.value=[2]
 await picker.applyModelSelection()
 assert.deepEqual(selectedModels.value,[2])
})
