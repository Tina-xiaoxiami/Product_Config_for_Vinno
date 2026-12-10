import test from 'node:test'
import assert from 'node:assert/strict'
import { buildProbeDraftChanges } from '../src/utils/probeDraftChanges.js'

const catalog = { probes: [{ id: 1, name: 'P1' }], variants: [{ id: 2, ipn: 'IPN-2', internal_model: 'P1a' }],
  features: [{ id: 3, name: '造影' }] }
const row = { probe_model_id: 1, variant_id: 2, feature_id: 3, current_status: 'supported' }
const models = [{ id: 4, series: 'V6', name: 'VINNO 6' }]
const compare = (before, after) => buildProbeDraftChanges(before, after, catalog, models, (_, name) => name)
const document = (changes = {}) => ({ scope: { model_ids: [4] }, rows: [row], overrides: {}, ...changes })

test('pending changes name the precise material, feature and before/after values', () => {
  const draft = document({ rows: [{ ...row, current_status: 'conditional', current_includes: ['甲状腺'] }] })
  assert.deepEqual(compare(document(), draft), [
    { scope: '共同总集', probe: 'P1 / P1a', ipn: 'IPN-2', feature: '造影', action: '修改', field: '现状状态', before: '支持', after: '条件支持' },
    { scope: '共同总集', probe: 'P1 / P1a', ipn: 'IPN-2', feature: '造影', action: '修改', field: '现状仅支持', before: '无', after: '甲状腺' },
  ])
})

test('pending changes distinguish explicit clear from inheritance and show scope changes', () => {
  const original = document({ overrides: { 4: { '1:2:3': { current_tender: ['腹部'], current_status: 'supported' } } } })
  const draft = document({ scope: { model_ids: [], excluded_model_ids: [4] },
    overrides: { 4: { '1:2:3': { current_excludes: [], current_status: 'supported' } } } })
  assert.deepEqual(compare(original, draft).map(({ scope, field, before, after }) => [scope, field, before, after]), [
    ['总集范围', '启用机型', 'V6 / VINNO 6', '无'],
    ['总集范围', '停用机型', '无', 'V6 / VINNO 6'],
    ['机型差异', '现状仅支持', '继承总集', '无'],
    ['机型差异', '现状排除', '继承总集', '无'],
    ['机型差异', '现状招标', '腹部', '继承总集'],
  ])
})

test('first publication and restored inheritance appear as added and removed records', () => {
  const draft = document({ overrides: { 4: { '1:2:3': { current_status: 'unsupported' } } } })
  assert.equal(compare(null, draft).filter(change => change.action === '新增').length, 2)
  assert.equal(compare(draft, document()).find(change => change.action === '移除').after, '继承总集')
})

test('order-only application changes and inactive metadata do not create false rows', () => {
  const original = document({ rows: [{ ...row, current_tender: ['腹部', '心脏'] }] })
  const draft = document({ rows: [{ ...row, current_notes: '', current_tender: ['心脏', '腹部', '腹部'] }], review_items: [{}] })
  assert.deepEqual(compare(original, draft), [])
})

test('sparse include override clears inherited exclusions in the displayed change', () => {
  const original = document({ overrides: { 4: { '1:2:3': { current_excludes: ['心脏'] } } } })
  const draft = document({ overrides: { 4: { '1:2:3': { current_includes: ['甲状腺'] } } } })
  assert.equal(compare(original, draft).find(change => change.field === '现状排除').after, '无')
})
