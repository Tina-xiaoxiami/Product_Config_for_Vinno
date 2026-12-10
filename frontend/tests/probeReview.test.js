import test from 'node:test'
import assert from 'node:assert/strict'
import { reviewMaterialOptions, reviewTargets, completeReview } from '../src/utils/probeReview.js'

const cat = { probes: [{id:1,name:'P',category_id:1}], variants:[
  {id:11,probe_model_id:1,internal_model:'P1',ipn:'A'}, {id:12,probe_model_id:1,internal_model:'P1',ipn:'A'},
  {id:13,probe_model_id:1,internal_model:'P1V',ipn:'V'}], features:[{id:7,name:'功能'}] }
const doc = {rows:[11,12].map(variant_id=>({probe_model_id:1,variant_id,feature_id:7,current_status:'pending'})),
  review_items:[{id:'issue',category:'material',probe:'P1X',feature_id:7,keys:[],source:'总表!D3',evidence:'√',reason:'待匹配'}]}

test('manual mapping groups identical existing materials without adding close variants', () => {
  const options = reviewMaterialOptions(doc,cat)
  const selected = options.find(m=>m.ipn==='A')
  const target = reviewTargets(doc,cat,doc.review_items[0],selected,7)
  assert.deepEqual(target.cell.keys,['1:11:7','1:12:7'])
  assert.deepEqual(target.newRows,[])
  const fresh = reviewTargets(doc,cat,doc.review_items[0],options.find(m=>m.ipn==='V'),7)
  assert.deepEqual(fresh.cell.keys,['1:13:7'])
  assert.equal(fresh.newRows.length,1)
  assert.equal(doc.rows.length,2)
})

test('pending resolution cannot clear issue; confirmed decision preserves source and old notes', () => {
  const copy=structuredClone(doc)
  assert.throws(()=>completeReview(copy,doc.review_items[0],['1:11:7']),/现状/)
  copy.rows[0].current_status='unsupported';copy.rows[0].notes='历史'
  completeReview(copy,doc.review_items[0],['1:11:7'])
  assert.equal(copy.review_items.length,0)
  assert.match(copy.rows[0].notes,/历史.*总表!D3/s)
  assert.equal(copy.rows[1].current_status,'pending')
})

test('a merged cell cannot close while its physical records disagree on status or application rules', () => {
  const keys = ['1:11:7','1:12:7']
  const base = structuredClone(doc)
  for (const row of base.rows) Object.assign(row, {current_status:'conditional', current_includes:['B','A'], current_excludes:[], current_tender:['X']})
  for (const patch of [{current_status:'unsupported'}, {current_includes:['A']}, {current_excludes:['B']}, {current_tender:[]}]) {
    const copy = structuredClone(base)
    Object.assign(copy.rows[1], patch)
    assert.throws(()=>completeReview(copy, copy.review_items[0], keys), /不一致/)
    assert.equal(copy.review_items.length, 1)
    assert.equal(copy.rows[0].notes, undefined)
  }
  base.rows[1].current_includes=['A','B','A']
  completeReview(base, base.review_items[0], keys)
  assert.equal(base.review_items.length, 0)
})
