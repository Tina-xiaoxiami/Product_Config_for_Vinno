import { cloneSubseriesGroups, subseriesPayload } from './subseriesEditor.js'

export function modelFitsSubseries(group, series) {
  const parents = group.series_names || (group.series ? [group.series] : [])
  return !parents.length || parents.includes(series)
}

export function assignModelSubseriesPayload(data, modelId, name) {
  const model = data.catalog.find(model => model.id === modelId)
  if (!model) throw new Error('型号已变化，请刷新后重试')
  name = name.trim()
  if (!name || name.length > 200) throw new Error('子系列名称需为 1–200 个字符')
  const groups = cloneSubseriesGroups(data.groups)
  let group = groups.find(group => group.name.trim() === name)
  if (group && !modelFitsSubseries(group, model.series)) throw new Error('此子系列不包含该型号所属系列，请选择其他子系列或在管理中调整')
  if (!group) {
    group = { name, series_names: [model.series], models: [] }
    groups.push(group)
  }
  group.models = [...new Set([...group.models, `id:${model.id}`])]
  // Omit combinations: the shared API preserves and validates existing references.
  return subseriesPayload(data.revision, groups)
}

export function modelSubseriesMemberships(data, modelId) {
  return data.groups.filter(group => group.model_ids.includes(modelId)).map(group => group.name)
}

export function sameModelSubseries(left, right) {
  return left.length === right.length && left.every(name => right.includes(name))
}

export function editModelSubseriesPayload(data, modelId, previous, selected) {
  const model = data.catalog.find(model => model.id === modelId)
  if (!model) throw new Error('型号已变化，请刷新后重试')

  const current = modelSubseriesMemberships(data, modelId)
  if (sameModelSubseries(current, selected)) return null
  if (!sameModelSubseries(current, previous)) {
    throw new Error('此型号的子系列已被修改，请关闭弹窗并重新打开后核对')
  }

  const options = new Map(data.groups.map(group => [group.name, group]))
  for (const name of selected) {
    const group = options.get(name)
    if (!group || (!current.includes(name) && !modelFitsSubseries(group, model.series))) {
      throw new Error(`子系列「${name}」已变化或不包含该型号的所属系列，请重新核对`)
    }
  }

  const changed = new Set([...current.filter(name => !selected.includes(name)), ...selected.filter(name => !current.includes(name))])
  const token = `id:${modelId}`
  const groups = cloneSubseriesGroups(data.groups)
  for (const group of groups) {
    if (!changed.has(group.name)) continue
    group.models = selected.includes(group.name)
      ? [...group.models, token]
      : group.models.filter(member => member !== token)
    if (!group.models.length) throw new Error(`子系列「${group.name}」至少需要保留一个型号，请先添加其他型号`)
  }
  const payload = subseriesPayload(data.revision, groups)
  // Keep untouched legacy definitions in their original name-based representation.
  payload.groups = payload.groups.map((group, index) => {
    const original = data.groups[index]
    return !changed.has(group.name) && original.series_names === undefined
      ? { name: original.name, series: original.series, models: [...original.models] }
      : group
  })
  return payload
}
