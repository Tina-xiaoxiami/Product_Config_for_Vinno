import test from 'node:test'
import assert from 'node:assert/strict'
import { assignModelSubseriesPayload, editModelSubseriesPayload, modelSubseriesMemberships } from '../src/utils/assignModelSubseries.js'
const data = {revision:'fresh',catalog:[{id:1,name:'VINNO 5',series:'China'},{id:2,name:'VINNO 5',series:'Oversea'}],groups:[{name:'国内',series:'China',models:['VINNO 5'],model_ids:[1],missing_models:[]}]}
test('assign uses exact market identity, deduplicates and preserves source', () => {
 const payload=assignModelSubseriesPayload(data,1,'国内')
 assert.deepEqual(payload.groups[0].model_ids,[1]);assert.equal(payload.revision,'fresh')
 assert.equal(payload.combinations,undefined)
 assert.deepEqual(data.groups[0].models,['VINNO 5'])
 assert.throws(()=>assignModelSubseriesPayload(data,2,'国内'),/所属系列/)
})
test('create trims new name and limits parent to the selected model market', () => {
 const payload=assignModelSubseriesPayload(data,2,' 新系列 ')
 assert.deepEqual(payload.groups[1],{name:'新系列',series_names:['Oversea'],model_ids:[2],models:[]})
 assert.throws(()=>assignModelSubseriesPayload(data,3,'新'),/型号已变化/)
 assert.throws(()=>assignModelSubseriesPayload(data,2,'  '),/名称/)
})

const memberships = {
  revision: 'current',
  catalog: [...data.catalog, { id: 3, name: 'VINNO 6', series: 'Oversea' }],
  groups: [
    { name: 'V全系列', series: '', models: ['VINNO 5', '原表未匹配'], model_ids: [1, 2], missing_models: ['原表未匹配'] },
    { name: '海外CE', series_names: ['Oversea'], series: 'Oversea', models: ['VINNO 6'], model_ids: [3], missing_models: [] },
    { name: '国内组', series: 'China', models: ['VINNO 5'], model_ids: [1], missing_models: [] },
  ],
  combinations: [{ name: '全部海外', sub_series: ['V全系列', '海外CE'] }],
}

test('editing memberships adds and removes only the selected market identity', () => {
  const previous = modelSubseriesMemberships(memberships, 2)
  assert.deepEqual(previous, ['V全系列'])
  const payload = editModelSubseriesPayload(memberships, 2, previous, ['海外CE'])
  assert.equal(payload.revision, 'current')
  assert.deepEqual(payload.groups, [
    { name: 'V全系列', series_names: [], model_ids: [1], models: ['原表未匹配'] },
    { name: '海外CE', series_names: ['Oversea'], model_ids: [3, 2], models: [] },
    { name: '国内组', series: 'China', models: ['VINNO 5'] },
  ])
  assert.equal(payload.combinations, undefined)
  assert.deepEqual(modelSubseriesMemberships(memberships, 2), previous)
})

test('a membership edit can clear all groups and preserves unrelated latest changes', () => {
  const latest = structuredClone(memberships)
  latest.groups[0].model_ids.push(3)
  const payload = editModelSubseriesPayload(latest, 2, ['V全系列'], [])
  assert.deepEqual(payload.groups[0].model_ids, [1, 3])
  assert.deepEqual(payload.groups[1].model_ids, [3])
})

test('stale membership changes are rejected, but repeating an already applied edit is harmless', () => {
  assert.throws(() => editModelSubseriesPayload(memberships, 2, ['海外CE'], []), /已被修改/)
  assert.equal(editModelSubseriesPayload(memberships, 2, ['海外CE'], ['V全系列']), null)
})

test('membership edits respect market compatibility and the last-member rule', () => {
  assert.throws(() => editModelSubseriesPayload(memberships, 2, ['V全系列'], ['国内组']), /所属系列/)
  assert.throws(() => editModelSubseriesPayload(memberships, 3, ['海外CE'], []), /海外CE.*至少需要保留/)
})
