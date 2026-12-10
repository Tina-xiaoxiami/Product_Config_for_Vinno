import { probeRuleKey, probeStatusLabel, describeProbeApplications, effectiveProbeRule } from './probeWorkspace.js'

const fields = [
  ['defined_status', '定义状态'], ['current_status', '现状状态'],
  ['defined_includes', '定义仅支持'], ['defined_excludes', '定义排除'], ['defined_tender', '定义招标'],
  ['current_includes', '现状仅支持'], ['current_excludes', '现状排除'], ['current_tender', '现状招标'],
  ['priority', '优先级'], ['notes', '说明'],
]
const scopeFields = [
  ['groups', '子系列'], ['combinations', '子系列组合'],
  ['model_ids', '启用机型'], ['excluded_model_ids', '停用机型'],
]

function setValues(values) {
  return [...new Set(values || [])].sort()
}

function valueOf(rule, field, modelRule) {
  if (modelRule && !Object.hasOwn(rule, field)) return undefined
  if (field.endsWith('_status')) return rule[field] || 'pending'
  if (field === 'notes' || field === 'priority') return rule[field] || ''
  return setValues(rule[field])
}

function displayValue(value, field) {
  if (value === undefined) return '继承总集'
  if (Array.isArray(value)) return value.join('、') || '无'
  return field.endsWith('_status') ? probeStatusLabel(value) : value || '无'
}

function ruleSummary(rule, modelRule) {
  if (!rule) return modelRule ? '继承总集' : '无记录'
  if (modelRule) {
    const changes = effectiveProbeRule({}, rule)
    return fields.filter(([field]) => Object.hasOwn(changes, field))
      .map(([field, label]) => label + ' ' + displayValue(valueOf(changes, field, true), field)).join('；')
  }
  return ['defined', 'current'].map(side => {
    const label = side === 'defined' ? '定义' : '现状'
    const applications = describeProbeApplications(rule, side)
    return [label + ' ' + probeStatusLabel(rule[side + '_status'] || 'pending'), applications].filter(Boolean).join(' · ')
  }).concat([rule.priority, rule.notes].filter(Boolean)).join('；')
}

function appendRuleChanges(output, context, left, right, modelRule = false) {
  if (!left || !right) {
    output.push({ ...context, action: left ? '移除' : '新增', field: '整条记录',
      before: ruleSummary(left, modelRule), after: ruleSummary(right, modelRule) })
    return
  }
  const oldRule = modelRule ? effectiveProbeRule({}, left) : left
  const newRule = modelRule ? effectiveProbeRule({}, right) : right
  for (const [field, label] of fields) {
    const before = valueOf(oldRule, field, modelRule), after = valueOf(newRule, field, modelRule)
    if (JSON.stringify(before) === JSON.stringify(after)) continue
    output.push({ ...context, action: '修改', field: label, before: displayValue(before, field), after: displayValue(after, field) })
  }
}

export function buildProbeDraftChanges(baseline, draft, catalog, models, featureName) {
  const before = baseline || { rows: [], overrides: {}, scope: {} }
  const commonBefore = new Map(before.rows.map(row => [probeRuleKey(row), row]))
  const commonAfter = new Map(draft.rows.map(row => [probeRuleKey(row), row]))
  const features = new Map(catalog.features.map(item => [item.id, item.name]))
  const probes = new Map(catalog.probes.map(item => [item.id, item.name]))
  const variants = new Map(catalog.variants.map(item => [item.id, item]))
  const modelLabels = new Map(models.map(item => [Number(item.id), [item.series, item.name].filter(Boolean).join(' / ')]))
  const modelLabel = id => modelLabels.get(Number(id)) || '机型 #' + id
  const changes = []

  for (const [field, label] of scopeFields) {
    const left = setValues(before.scope[field]), right = setValues(draft.scope[field])
    if (JSON.stringify(left) === JSON.stringify(right)) continue
    const labels = values => (field.endsWith('model_ids') ? values.map(modelLabel) : values).join('、') || '无'
    changes.push({ scope: '总集范围', action: '修改', field: label, before: labels(left), after: labels(right) })
  }
  function identity(key) {
    const [probeId, variantId, featureId] = key.split(':').map(Number)
    const variant = variants.get(variantId)
    const probe = probes.get(probeId) || '探头 #' + probeId
    return {
      probe: [probe, variant?.internal_model !== probe && variant?.internal_model].filter(Boolean).join(' / '),
      ipn: variant?.ipn || (variantId && !variant ? '物料 #' + variantId : ''),
      feature: featureName(featureId, features.get(featureId) || '功能 #' + featureId),
    }
  }
  for (const key of new Set([...commonBefore.keys(), ...commonAfter.keys()])) {
    const left = commonBefore.get(key), right = commonAfter.get(key)
    if (JSON.stringify(left) === JSON.stringify(right)) continue
    appendRuleChanges(changes, { scope: '共同总集', ...identity(key) }, left, right)
  }
  for (const modelId of new Set([...Object.keys(before.overrides), ...Object.keys(draft.overrides)])) {
    const left = before.overrides[modelId] || {}, right = draft.overrides[modelId] || {}
    for (const key of new Set([...Object.keys(left), ...Object.keys(right)])) {
      if (JSON.stringify(left[key]) === JSON.stringify(right[key])) continue
      appendRuleChanges(changes, { scope: '机型差异', model: modelLabel(modelId), ...identity(key) }, left[key], right[key], true)
    }
  }
  return changes
}
