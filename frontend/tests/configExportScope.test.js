import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const source = readFileSync(new URL('../src/views/Config.vue', import.meta.url), 'utf8')
const ref = value => ({ value })
const deferred = () => {
  let resolve
  const promise = new Promise(complete => { resolve = complete })
  return { promise, resolve }
}

function exporter({ waitForDraftSaves = async () => {}, response } = {}) {
  const calls = [], downloads = [], messages = []
  const context = {
    selectedSeries: ref([1, 2]),
    selectedModels: ref([30, 10, 30, 50]),
    allModelsMap: ref(new Map([[10, { seriesId: 1 }], [30, { seriesId: 2 }], [50, { seriesId: 3 }]])),
    configReady: ref(true), loading: ref(false), applyingModelGroup: ref(false),
    reviewInteractionLocked: ref(false), exporting: ref(false),
    visibleConfigFields: ref(['current_config', 'selection_config']),
    visibleColumns: { zh_desc: true, ipn: false },
    filteredTableData: ref([{ id: 4 }, { id: 7 }]),
    draftBatchMap: ref(new Map([[1, 'draft-1']])),
    draftChanges: ref(new Map([
      ['7_10_current_config', { oldValue: 'X', newValue: '△', changeType: 'update' }],
      ['99_10_current_config', { oldValue: 'X', newValue: '△', changeType: 'update' }],
      ['7_50_current_config', { oldValue: 'X', newValue: '△', changeType: 'update' }]
    ])),
    deletedItemModelMap: ref(new Map([[4, new Set([10, 50])]])),
    draftDeleteValues: ref(new Map([['4_10', { current_config: 'X' }]])),
    newItemModelMap: ref(new Map([[7, new Set([30])]])),
    waitForDraftSaves,
    exportOriginalExcel: async modelIds => {
      calls.push(modelIds)
      return response ? response() : { blob: new Blob(), filename: 'Export_SpecExcel_20261208120000.xlsx' }
    },
    exportExcel: async (seriesId, params) => {
      calls.push({ seriesId, params })
      return new Blob([], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    },
    Blob,
    window: { URL: { createObjectURL: () => 'blob:test', revokeObjectURL() {} } },
    document: {
      createElement: () => ({ setAttribute: (_, filename) => downloads.push(filename), click() {} }),
      body: { appendChild() {}, removeChild() {} }
    },
    ElMessage: Object.fromEntries(['warning', 'success', 'error'].map(type => [type, message => messages.push(message)]))
  }
  const start = source.indexOf('const handleExport =')
  const end = source.indexOf('\n// 批量修改', start)
  const handleExport = new Function(...Object.keys(context),
    source.slice(start, end) + '\nreturn handleExport')(...Object.values(context))
  return { ...context, handleExport, calls, downloads, messages }
}

test('the export menu routes to the two export modes', () => {
  const menu = source.match(/<el-dropdown[^>]*@command="handleExport"[^>]*>[\s\S]*?<\/el-dropdown>/)?.[0] ?? ''
  assert.match(menu, /command="original"[^>]*>按导入原表导出/)
  assert.match(menu, /command="filtered"[^>]*>导出当前筛选结果/)
})

test('original-format export ignores row and column filters and keeps the backend download name', async () => {
  const app = exporter()
  app.filteredTableData.value = []
  app.visibleConfigFields.value = []
  await app.handleExport('original')
  assert.deepEqual(app.calls, [[30, 10]])
  assert.deepEqual(app.downloads, ['Export_SpecExcel_20261208120000.xlsx'])
})

test('the download waits for draft saves, freezes the model scope and blocks duplicate requests', async () => {
  const pending = deferred()
  const app = exporter({ waitForDraftSaves: () => pending.promise })
  const download = app.handleExport('original')
  await app.handleExport('filtered')
  assert.deepEqual(app.calls, [])
  app.selectedModels.value = [10]
  app.selectedSeries.value = [1]
  pending.resolve()
  await download
  assert.deepEqual(app.calls, [[30, 10]])
  assert.equal(app.exporting.value, false)
})

test('an empty selection leaves the source columns untouched by not making a download request', async () => {
  const app = exporter()
  app.selectedModels.value = []
  await app.handleExport('original')
  assert.deepEqual(app.calls, [])
  assert.match(app.messages[0], /选择.*机型/)
})

test('an unavailable original workbook shows the backend explanation instead of downloading an error', async () => {
  const app = exporter({ response: async () => {
    const data = new Blob([JSON.stringify({ detail: '未找到导入原件' })], { type: 'application/json' })
    throw { response: { data } }
  } })
  await app.handleExport('original')
  assert.deepEqual(app.downloads, [])
  assert.deepEqual(app.messages, ['未找到导入原件'])
})

test('filtered export sends all matching rows, selected model groups and visible configuration fields', async () => {
  const app = exporter()
  await app.handleExport('filtered')
  assert.deepEqual(app.calls, [{
    seriesId: 2,
    params: {
      series_ids: [2, 1], item_ids: '4,7', model_ids: '30,10', visible_fields: 'current_config,selection_config',
      visible_item_fields: ['zh_desc'],
      draft_changes: JSON.stringify({ '7_10_current_config': { oldValue: 'X', newValue: '△', changeType: 'update' } }),
      deleted_items: JSON.stringify({ '4_10': { current_config: 'X' } }),
      new_items: JSON.stringify({ '7_30': true })
    }
  }])
  assert.deepEqual(app.downloads, ['Export_SpecExcel_当前筛选结果.xlsx'])
})

test('an empty filtered view never falls back to a full export', async () => {
  const app = exporter()
  app.filteredTableData.value = []
  await app.handleExport('filtered')
  assert.deepEqual(app.calls, [])
  assert.match(app.messages[0], /没有数据可导出/)
})

test('filtered export freezes the row and field scope while pending draft writes complete', async () => {
  const pending = deferred()
  const app = exporter({ waitForDraftSaves: () => pending.promise })
  app.selectedSeries.value = [1]
  const download = app.handleExport('filtered')
  app.filteredTableData.value = [{ id: 99 }]
  app.visibleConfigFields.value = ['rd_status']
  app.visibleColumns.zh_desc = false
  pending.resolve()
  await download
  assert.equal(app.calls[0].params.item_ids, '4,7')
  assert.equal(app.calls[0].params.visible_fields, 'current_config,selection_config')
  assert.deepEqual(app.calls[0].params.visible_item_fields, ['zh_desc'])
  assert.deepEqual(app.downloads, ['Export_SpecExcel_当前筛选结果.xlsx'])
})

test('partial original export downloads the file and names missing models alongside unmatched rows', async () => {
  const app = exporter({ response: async () => ({
    blob: new Blob(), filename: 'export.xlsx', skippedModelCount: 1, skippedModelIds: [10], unmatchedRows: 2
  }) })
  app.allModelsMap.value.get(10).displayName = '[12345678] M'
  await app.handleExport('original')
  assert.deepEqual(app.downloads, ['export.xlsx'])
  assert.match(app.messages[0], /已导出 1 个机型/)
  assert.match(app.messages[0], /跳过.*\[12345678\] M/)
  assert.match(app.messages[0], /2 行/)
})
