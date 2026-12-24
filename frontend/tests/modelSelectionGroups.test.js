import test from 'node:test'
import assert from 'node:assert/strict'
import { buildModelSelectionGroup, resolveGroupSeries, resolveGroupModels, loadModelSelectionGroups, saveModelSelectionGroups } from '../src/utils/modelSelectionGroups.js'
const models = new Map([
 [10, { id: 10, name: '9E Super', seriesId: 1, seriesName: 'China' }],
 [20, { id: 20, name: '9E Pro', seriesId: 1, seriesName: 'China' }],
 [30, { id: 30, name: '9E Super', seriesId: 2, seriesName: 'Oversea' }]
])
const group = () => buildModelSelectionGroup(' 常用机型 ', [20, 10, 30, 20], models, 'group-1')
const memoryStorage = () => { const values = new Map(); return { getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) } }
test('saves ordered unique selection and validates empty names and selections', () => {
 const saved = group(); assert.equal(saved.name, '常用机型'); assert.deepEqual(saved.models.map(m => m.id), [20, 10, 30])
 assert.throws(() => buildModelSelectionGroup(' ', [10], models, 'g')); assert.throws(() => buildModelSelectionGroup('empty', [], models, 'g'))
})
test('persists, renames, updates and deletes groups across reloads', () => {
 const storage = memoryStorage(), saved = [group()]; saveModelSelectionGroups(saved, storage); assert.deepEqual(loadModelSelectionGroups(storage), saved)
 saveModelSelectionGroups([{ ...saved[0], name: '新名称', models: [saved[0].models[0]] }], storage)
 assert.equal(loadModelSelectionGroups(storage)[0].name, '新名称'); assert.equal(loadModelSelectionGroups(storage)[0].models.length, 1)
 saveModelSelectionGroups([], storage); assert.deepEqual(loadModelSelectionGroups(storage), [])
})
test('recovers by series and model name after IDs change without selecting reused IDs', () => {
 const saved = group(); assert.deepEqual(resolveGroupSeries(saved, [{ id: 7, name: 'China' }, { id: 8, name: 'Oversea' }]), { ids: [7, 8], missing: 0 })
 const moved = new Map([[20, { id: 20, name: 'Wrong model', seriesName: 'China' }], [71, { id: 71, name: '9E Super', seriesName: 'China' }], [72, { id: 72, name: '9E Pro', seriesName: 'China' }], [81, { id: 81, name: '9E Super', seriesName: 'Oversea' }]])
 assert.deepEqual(resolveGroupModels(saved, moved), { ids: [72, 71, 81], missing: 0 })
})
test('reports missing or ambiguous models and retains surviving selection', () => {
 assert.deepEqual(resolveGroupModels(group(), new Map([[10, models.get(10)]])), { ids: [10], missing: 2 })
 assert.deepEqual(resolveGroupModels(group(), new Map([[10, models.get(10)], [11, { ...models.get(10), id: 11 }]])), { ids: [], missing: 3 })
 assert.deepEqual(resolveGroupSeries(group(), [{ id: 1, name: 'China' }]), { ids: [1], missing: 1 })
})
test('surfaces invalid storage and quota errors instead of pretending to save', () => {
 assert.throws(() => loadModelSelectionGroups({ getItem: () => 'broken' })); assert.throws(() => loadModelSelectionGroups({ getItem: () => '{"name":"wrong"}' }))
 assert.throws(() => saveModelSelectionGroups([group()], { setItem: () => { throw new Error('full') } }), /full/)
})

test('saved old-name groups resolve a renamed model through source identity or alias', () => {
 const renamed = new Map([[77, { id: 77, name: 'VINNO 9 综合版', seriesName: 'China', source_uuid: 'same-source', aliases: ['VINNO 9_Private', 'VINNO 9 综合版'] }]])
 assert.deepEqual(resolveGroupModels({ models: [{ name: 'VINNO 9_Private', seriesName: 'China' }] }, renamed), { ids: [77], missing: 0 })
 assert.deepEqual(resolveGroupModels({ models: [{ name: 'anything', seriesName: 'China', source_uuid: 'same-source' }] }, renamed), { ids: [77], missing: 0 })
 assert.deepEqual(resolveGroupModels({ models: [{ name: 'VINNO 9 综合版', seriesName: 'China', source_uuid: 'different-source' }] }, renamed), { ids: [], missing: 1 })
})

test('namesakes keep distinct headers, saved identities and selection across reordered IDs', async () => {
  const { getModelShortName } = await import('../src/utils/modelHelpers.js')
  const { buildModelSelectionTree } = await import('../src/utils/modelSelectionTree.js')
  const pair = ['12345678', 'abcd9876'].map((prefix, i) => ({
    id: i + 1, name: 'M', seriesId: 1, seriesName: 'China',
    source_uuid: prefix + '-2222-4333-8444-111111111111', displayName: '[' + prefix + '] M'
  }))
  const byId = new Map(pair.map(m => [m.id, m]))
  assert.deepEqual([1, 2].map(id => getModelShortName(byId, id)), ['[12345678] M', '[abcd9876] M'])
  const saved = buildModelSelectionGroup('pair', [2, 1], byId, 'test')
  assert.deepEqual(saved.models.map(m => m.name), ['M', 'M'])
  const swapped = new Map(pair.map(m => [3 - m.id, { ...m, id: 3 - m.id }]))
  assert.deepEqual(resolveGroupModels(saved, swapped), { ids: [1, 2], missing: 0 })
  const tree = buildModelSelectionTree(
    [{ models: pair.map(m => ({ id: m.id, name: m.displayName })) }],
    [{ name: 'All', sub_series: ['Set'] }],
    { catalog: pair.map(m => ({ ...m, series: 'China', series_id: 1 })), groups: [{ name: 'Set', model_ids: [1, 2] }] }
  )
  assert.deepEqual(tree[0].groups[0].models.map(m => m.name), pair.map(m => m.displayName))
})
