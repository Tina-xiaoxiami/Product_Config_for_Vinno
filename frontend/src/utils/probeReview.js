import { newProbeMaterialRows, probePhysicalKey } from './probeMatrix.js'
import { probeRuleKey } from './probeWorkspace.js'

export const reviewCategories = { conflict: '资料冲突', evidence: '缺少佐证', material: '物料未匹配' }

export function reviewMaterialOptions(document, catalog) {
  const present = new Set(document.rows.map(r => r.probe_model_id + ':' + (r.variant_id || 0)))
  const groups = new Map()
  const variants = new Map()
  for (const variant of catalog.variants) {
    if (!variants.has(variant.probe_model_id)) variants.set(variant.probe_model_id, [])
    variants.get(variant.probe_model_id).push(variant)
  }
  for (const p of catalog.probes) {
    const members = variants.get(p.id) || []
    for (const v of members.length ? members : [null]) {
      const identity = p.id + ':' + (v?.id || 0)
      if (p.selectable === false && !present.has(identity)) continue
      const key = v && !v.ipn && !v.internal_model ? identity : probePhysicalKey(p.id, v, v?.id)
      const option = groups.get(key) || {key, identities:[], present:[], probe:p.name, internal:v?.internal_model || '', ipn:v?.ipn || '', notes:v?.notes || ''}
      option.identities.push(identity)
      if (present.has(identity)) option.present.push(identity)
      groups.set(key, option)
    }
  }
  return [...groups.values()].map(o => ({
    ...o, label: [...new Set([o.probe, o.internal, o.ipn && 'IPN ' + o.ipn, o.notes].filter(Boolean))].join(' · ')
      + (o.present.length ? '' : '（将加入总集）'),
  })).sort((a,b) => Number(Boolean(b.present.length))-Number(Boolean(a.present.length)) || a.label.localeCompare(b.label))
}

export function reviewTargets(document, catalog, item, material, featureId) {
  if (!catalog.features.some(f => f.id === featureId)) throw new Error('请选择总集功能')
  let keys = item.keys || []
  let newRows = []
  if (material) {
    const identities = material.present.length ? material.present : [material.identities[0]]
    if (!material.present.length) newRows = newProbeMaterialRows(identities[0], catalog)
    keys = identities.map(identity => identity + ':' + featureId)
  }
  if (!keys.length) throw new Error('请选择对应的探头物料')
  const records = new Map([...document.rows, ...newRows].map(row => [probeRuleKey(row), row]))
  const rows = keys.map(k => records.get(k))
  if (rows.some(r => !r || r.feature_id !== featureId)) throw new Error('目标物料已变化，请重新匹配')
  return {newRows, cell: {...rows[0], keys, records: rows}}
}

export function completeReview(document, item, keys) {
  const targetKeys = new Set(keys)
  const rows = document.rows.filter(r => targetKeys.has(probeRuleKey(r)))
  if (!rows.length || rows.length !== targetKeys.size || rows.some(r => !['supported','conditional','unsupported'].includes(r.current_status))) {
    throw new Error('请为所选物料确认现状后再完成核对')
  }
  const rules = rows.map(row => JSON.stringify([
    row.current_status,
    ...['current_includes', 'current_excludes', 'current_tender'].map(key => [...new Set(row[key] || [])].sort()),
  ]))
  if (new Set(rules).size !== 1) {
    throw new Error('合并物料的现状或应用条件不一致，请显式选定需要统一的字段')
  }
  const reference = '核对依据：' + item.probe + ' · ' + item.source
  for (const row of rows) {
    if (row.notes?.includes(reference)) continue
    const notes = [row.notes, reference].filter(Boolean).join('\n')
    if (notes.length > 4000) throw new Error('说明与核对来源合计超过 4000 字，请缩短说明')
    const excerpt = item.evidence ? ' · ' + item.evidence : ''
    row.notes = notes + (excerpt.length <= 4000 - notes.length ? excerpt : '')
  }
  document.review_items = document.review_items.filter(i => i.id !== item.id)
}
