import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { applyProbeRule, removeProbeRule, probeRuleKey, probeStatusLabel } from '../src/utils/probeWorkspace.js'

const fixture = () => ({ scope: { model_ids: [1, 2] }, rows: [{ probe_model_id: 5, variant_id: 6, feature_id: 7, current_status: 'supported' }], overrides: { '2': { '5:6:7': { current_status: 'unsupported' } } } })
test('common edits retain each model exception and do not mutate the baseline', () => {
  const original = fixture()
  const changed = applyProbeRule(original, '5:6:7', { current_status: 'conditional' }, [])
  assert.equal(changed.rows[0].current_status, 'conditional')
  assert.equal(changed.overrides['2']['5:6:7'].current_status, 'unsupported')
  assert.equal(original.rows[0].current_status, 'supported')
})
test('explicit model differences target only deduplicated selected models', () => {
  const changed = applyProbeRule(fixture(), '5:6:7', { current_excludes: ['心脏'] }, [2, 2])
  assert.deepEqual(changed.overrides['2']['5:6:7'].current_excludes, ['心脏'])
  assert.equal(changed.overrides['1'], undefined)
  assert.throws(() => applyProbeRule(fixture(), '5:6:7', {}, [99]))
})
test('removing a total entry removes its exceptions without leaving orphan differences', () => {
  const removed = removeProbeRule(fixture(), '5:6:7')
  assert.equal(removed.rows.length, 0)
  assert.equal(removed.overrides['2']['5:6:7'], undefined)
  assert.equal(probeRuleKey(fixture().rows[0]), '5:6:7')
  assert.equal(probeStatusLabel('pending'), '待确认')
  assert.equal(probeStatusLabel('not_applicable'), '不适用')
})

// Exercise the real event handlers without starting a browser or replacing their
// business behavior with a second implementation in the test.
const viewSource = readFileSync(new URL('../src/views/ProbeConfig.vue', import.meta.url), 'utf8')
function handler(name, dependencies) {
  const start = viewSource.search(new RegExp(`(?:async )?function ${name}\\(`))
  assert.notEqual(start, -1, `Missing view handler ${name}`)
  const rest = viewSource.slice(start)
  const boundary = rest.search(/\n(?=(?:async )?function |const |onBeforeRouteLeave|onMounted|onUnmounted|watch\()/)
  assert.notEqual(boundary, -1, `Missing boundary after ${name}`)
  return new Function(...Object.keys(dependencies), `${rest.slice(0, boundary)}\nreturn ${name}`)(...Object.values(dependencies))
}
const ref = value => ({ value })
const copy = value => JSON.parse(JSON.stringify(value))

test('canceling new-workspace navigation preserves unsaved edits without creating data', async () => {
  let requests = 0
  const create = handler('create', {
    allowDiscardLocal: async () => false,
    run: async callback => callback(),
    api: { createProbeWorkspace: async () => { requests++; throw new Error('Unexpected creation') } },
  })
  await create()
  assert.equal(requests, 0)
})

test('refreshing shared scope discards local edits, reloads revision and removes departed model exceptions', async () => {
  const server = {
    id: 3, revision: 7,
    data: { scope: { groups: ['V6'], combinations: [] }, rows: [{ notes: 'saved' }],
      overrides: { '1': { row: { notes: 'keep' } }, '2': { row: { notes: 'departed' } } } },
  }
  const current = ref({ id: 3, revision: 6 })
  const document = ref({ ...copy(server.data), rows: [{ notes: 'unsaved' }] })
  const shared = ref({ groups: [{ name: 'V6', model_ids: [1] }], combinations: [] })
  let persisted
  const refresh = handler('refreshScope', {
    allowDiscardLocal: async () => true,
    run: async callback => callback(), loadShared: async () => {},
    api: { getProbeWorkspace: async id => { assert.equal(id, 3); return copy(server) } },
    current, document, shared, scopeGroups: ref([]), scopeCombinations: ref([]),
    assign: value => { current.value = value; document.value = copy(value.data) },
    persist: async refresh => { persisted = { refresh, revision: current.value.revision, document: copy(document.value) } },
  })
  await refresh()
  assert.equal(persisted.refresh, true)
  assert.equal(persisted.revision, 7)
  assert.equal(persisted.document.rows[0].notes, 'saved')
  assert.deepEqual(Object.keys(persisted.document.overrides), ['1'])
})

test('editing only a model note keeps inherited support sparse and follows later total changes', () => {
  const document = ref(fixture())
  const apply = handler('applyEdit', {
    activeReview: ref(null), editTouchedFields: ref([]), matrixEditKeys: ref([]), editIsNew: ref(false), tab: ref('models'), editModels: ref([1]),
    editRule: ref({ current_status: 'supported', notes: 'model note' }),
    editOriginalRule: ref({ current_status: 'supported', notes: '' }),
    document, editKey: ref('5:6:7'), applyProbeRule, editing: ref(true),
    ElMessage: { error: error => assert.fail(error) },
  })
  apply()
  assert.deepEqual(document.value.overrides['1']['5:6:7'], { notes: 'model note' })
  const later = applyProbeRule(document.value, '5:6:7', { current_status: 'unsupported' }, [])
  const result = { ...later.rows[0], ...later.overrides['1']['5:6:7'] }
  assert.equal(result.current_status, 'unsupported')
  assert.equal(result.notes, 'model note')
})

test('an unchanged model edit does not create an empty exception or a fake draft', () => {
  const baseline = fixture()
  const result = applyProbeRule(baseline, '5:6:7', {}, [1])
  assert.deepEqual(result, baseline)
})

test('a model edit with no target cannot modify the shared total', () => {
  const baseline = fixture(), document = ref(copy(baseline)), messages = []
  const apply = handler('applyEdit', {
    activeReview: ref(null), editTouchedFields: ref([]), matrixEditKeys: ref([]), editIsNew: ref(false), tab: ref('models'), editModels: ref([]),
    document, editing: ref(true), ElMessage: { error: message => messages.push(message) },
  })
  apply()
  assert.equal(messages.length, 1)
  assert.deepEqual(document.value, baseline)
})

test('confirming route leave discards local changes so cached reactivation can load restored drafts', async () => {
  const document = ref({ rows: [{ notes: 'unsaved' }] })
  const saved = ref(JSON.stringify({ rows: [{ notes: 'saved' }] }))
  const leave = handler('leaveWorkspace', {
    busy: ref(false), editing: ref(false), importVisible: ref(false), dirty: ref(true), document, saved,
    allowDiscardLocal: async () => true,
  })
  assert.equal(await leave(), true)
  assert.equal(document.value.rows[0].notes, 'saved')
})

test('mixed matrix edit can unify to the first value without overwriting unrelated differences', () => {
  const document=ref({scope:{model_ids:[1]},rows:[{probe_model_id:1,variant_id:1,feature_id:2,current_status:'supported',notes:'first'},{probe_model_id:1,variant_id:2,feature_id:2,current_status:'unsupported',notes:'second'}],overrides:{}})
  const apply=handler('applyEdit', {activeReview:ref(null), editTouchedFields:ref(['current_status']),matrixEditKeys:ref(['1:1:2','1:2:2']),editIsNew:ref(false),tab:ref('total'),editModels:ref([]),editRule:ref({current_status:'supported',notes:'first'}),editOriginalRule:ref({current_status:null,notes:'first'}),document,editKey:ref('1:1:2'),applyProbeRule,editing:ref(true),ElMessage:{error:error=>assert.fail(error)}})
  apply()
  assert.deepEqual(document.value.rows.map(r=>r.current_status),['supported','supported'])
  assert.deepEqual(document.value.rows.map(r=>r.notes),['first','second'])
})
test('restoring matrix inheritance removes selected exceptions and preserves other models', async () => {
  const document=ref(fixture())
  const restore=handler('restoreInheritance',{document,copy,editModels:ref([2]),matrixEditKeys:ref(['5:6:7']),editing:ref(true),ElMessageBox:{confirm:async()=>{}},ElMessage:{warning:message=>assert.fail(message)}})
  await restore()
  assert.equal(document.value.overrides['2']['5:6:7'],undefined)
  assert.equal(document.value.rows[0].current_status,'supported')
})

test('material sync saves the current draft through the shared revision and scope path', async () => {
  const calls=[]
  const sync=handler('syncMaterials',{run:async callback=>callback(),persist:async(...args)=>calls.push(args),catalog:ref({}),api:{getProbeCatalog:async()=>({})},ElMessage:{success:()=>{}}})
  await sync()
  assert.deepEqual(calls,[[false,true]])
})
