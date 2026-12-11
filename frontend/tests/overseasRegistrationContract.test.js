import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { effectScope, nextTick, ref } from 'vue'
import { registrationComparisonKey, registrationModelOptions } from '../src/utils/overseasRegistrationModels.js'
import { useRegistrationTableViewport } from '../src/utils/useRegistrationTableViewport.js'


const read = relativePath => readFileSync(new URL(relativePath, import.meta.url), 'utf8')


test('registration management exposes a simple overseas history query', () => {
  const view = read('../src/views/RegistrationManage.vue')
  const api = read('../src/api/data.js')

  assert.match(view, /label="海外注册查询"/)
  assert.match(view, /data-testid="overseas-registration-query"/)
  assert.match(view, /仅注册历史数据/)
  assert.doesNotMatch(view, /不会进入当前配置管理列表|overseas-snapshot-row/)
  assert.match(view, /getOverseasRegistrationCountries/)
  assert.match(view, /getOverseasRegistrationRelations/)
  assert.match(api, /api\.get\('\/registrations\/overseas\/countries'/)
  assert.match(api, /api\.get\('\/registrations\/overseas\/relations'/)
})

test('the overseas table fits above its pager and returns to the first row when the page or result changes', async t => {
  let top = 180
  let measureOnResize
  const resets = []
  globalThis.window = {
    innerHeight: 780,
    addEventListener() {},
    removeEventListener() {}
  }
  globalThis.ResizeObserver = class {
    constructor(callback) { measureOnResize = callback }
    observe() {}
    disconnect() {}
  }
  const tableScope = effectScope()
  t.after(() => {
    tableScope.stop()
    delete globalThis.window
    delete globalThis.ResizeObserver
  })
  const page = ref(1)
  const rows = ref([{ id: 1 }])
  const maxHeight = tableScope.run(() => useRegistrationTableViewport({
    region: ref({
      closest: selector => selector === '.workspace-content' ? { getBoundingClientRect: () => ({ top: 15, bottom: 760 }) } : null,
      getClientRects: () => [{}],
      getBoundingClientRect: () => ({ top })
    }),
    controls: ref({}),
    table: ref({ setScrollTop: position => resets.push(position) }),
    page,
    rows
  }))

  await nextTick()
  assert.equal(maxHeight.value, 516)
  top = 220
  measureOnResize()
  assert.equal(maxHeight.value, 476)
  page.value = 2
  await nextTick()
  assert.deepEqual(resets, [0])
  rows.value = [{ id: 51 }]
  await nextTick()
  assert.deepEqual(resets, [0, 0])
})

test('both overseas tables share one CSS height limit so the initial cap cannot override later measurements', () => {
  const views = [
    [read('../src/views/RegistrationManage.vue'), 'overseasTable'],
    [read('../src/components/OverseasRegistrationCompare.vue'), 'table']
  ]
  for (const [view, refName] of views) {
    const table = view.match(new RegExp(`<el-table ref="${refName}"[\\s\\S]*?>[ \\t]*\\n`))?.[0]
    assert.match(table, /max-height="var\(--registration-table-height\)"/)
    assert.doesNotMatch(table, /\s:height=/)
    assert.match(view, /'--registration-table-height':/)
  }
})

test('registration management exposes a generic source-row review center', () => {
  const view = read('../src/views/RegistrationManage.vue')
  const api = read('../src/api/data.js')

  assert.match(view, /label="数据审核与修正"/)
  assert.match(view, /data-testid="data-review-center"/)
  assert.match(view, /原始识别值/)
  assert.match(view, /修正后内容/)
  assert.match(view, /查看原文/)
  assert.match(view, /knowledge_document_chunk/)
  assert.match(view, /识别正文/)
  assert.match(view, /getDataReviewBatches/)
  assert.match(view, /getDataReviewItems/)
  assert.match(view, /updateDataReviewItem/)
  assert.match(api, /api\.get\('\/knowledge\/review-batches'/)
  assert.match(api, /api\.get\('\/knowledge\/review-items'/)
  assert.match(api, /api\.put\(`\/knowledge\/review-items\/\$\{id\}`/)
})

test('the model picker uses options from the selected country, and only coalesces normalized names in comparison mode', () => {
  const rows = [
    { country_code: 'IN', model_name: 'E10', model_key: 'e10', comparison_key: 'e10' },
    { country_code: 'TH', model_name: 'E10P', model_key: 'e10p', comparison_key: 'e10p' },
    { country_code: 'CE', model_name: 'VINNO E10', model_key: 'vinno e10', comparison_key: 'e10' }
  ]
  assert.deepEqual(registrationModelOptions(rows, ['IN']), [{ key: 'e10', name: 'E10' }])
  assert.deepEqual(registrationModelOptions(rows, ['CE', 'IN'], 'comparison_key'), [{ key: 'e10', name: 'E10' }])
  assert.equal(registrationComparisonKey(' ＶＩＮＮＯ　Ｅ１０Ｐ '), 'e10p')
  assert.notEqual(registrationComparisonKey('VINNO E10P'), registrationComparisonKey('E10'))
})
