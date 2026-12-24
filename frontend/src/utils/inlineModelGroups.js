import { cloneSubseriesGroups, cloneSubseriesCombinations, subseriesPayload } from './subseriesEditor.js'
import { modelFitsSubseries } from './assignModelSubseries.js'

export function groupChange(data, node, { name, ids }) {
  const groups = cloneSubseriesGroups(data.groups).map((group, editorKey) => ({ ...group, editorKey }))
  const combos = cloneSubseriesCombinations(data.combinations, groups)
  const list = node.children ? combos : groups
  const target = list.find(item => item.name === node.label)
  if (!target) throw new Error('分组已变化，请刷新后重试')
  if (name) {
    if (list.some(item => item.name === name)) throw new Error('该名称已存在')
    target.name = name
  }
  for (const id of ids || []) {
    const model = data.catalog.find(item => item.id === id)
    if (!model || !modelFitsSubseries(target, model.series)) throw new Error('型号与所属系列不匹配')
    target.models.push('id:' + id)
  }
  const payload = subseriesPayload(data.revision, groups, combos)
  data.groups.forEach((group, index) => {
    if (group.series_names === undefined && !(ids && target === groups[index])) {
      payload.groups[index] = { name: groups[index].name, series: group.series, models: group.models }
    }
  })
  return payload
}
