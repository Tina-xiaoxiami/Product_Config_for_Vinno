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
    waitForDraftSaves,
    exportOriginalExcel: async modelIds => {
      calls.push(modelIds)
      return response ? response() : { blob: new Blob(), filename: 'Export_SpecExcel_20261208120000.xlsx' }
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
  const end = source.indexOf('\nconst ', start + 1)
  const handleExport = new Function(...Object.keys(context),
    source.slice(start, end) + '\nreturn handleExport')(...Object.values(context))
  return { ...context, handleExport, calls, downloads, messages }
}

test('configuration export sends only selected model IDs and keeps the original-format download name', async () => {
  const app = exporter()
  await app.handleExport()
  assert.deepEqual(app.calls, [[30, 10]])
  assert.deepEqual(app.downloads, ['Export_SpecExcel_20261208120000.xlsx'])
})

test('the download waits for draft saves, freezes the model scope and blocks duplicate requests', async () => {
  const pending = deferred()
  const app = exporter({ waitForDraftSaves: () => pending.promise })
  const download = app.handleExport()
  await app.handleExport()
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
  await app.handleExport()
  assert.deepEqual(app.calls, [])
  assert.match(app.messages[0], /选择.*机型/)
})

test('an unavailable original workbook shows the backend explanation instead of downloading an error', async () => {
  const app = exporter({ response: async () => {
    const data = new Blob([JSON.stringify({ detail: '未找到导入原件' })], { type: 'application/json' })
    throw { response: { data } }
  } })
  await app.handleExport()
  assert.deepEqual(app.downloads, [])
  assert.deepEqual(app.messages, ['未找到导入原件'])
})
