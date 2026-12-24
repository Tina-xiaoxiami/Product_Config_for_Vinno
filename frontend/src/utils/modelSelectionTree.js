function catalogSeriesMarket(series) {
  if (/-china$/i.test(series)) return 'China'
  if (/-oversea$/i.test(series)) return 'Oversea'
  return null
}

function completeSubseriesGroups(scopedGroups, definition) {
  if (!definition?.catalog?.length || !definition.groups) return scopedGroups
  const visibleNames = new Map(scopedGroups.flatMap(group => group.models.map(model => [model.id, model.name])))
  const models = new Map(definition.catalog.map(model => [model.id, model]))
  return definition.groups.flatMap(subseries => {
    const groups = new Map()
    for (const id of subseries.model_ids || []) {
      const model = models.get(id)
      if (!model) continue
      const key = JSON.stringify([model.series_id, subseries.name])
      if (!groups.has(key)) {
        groups.set(key, {
          key, label: model.series + ' / ' + subseries.name,
          subseries: true, subseriesName: subseries.name, market: catalogSeriesMarket(model.series),
          models: []
        })
      }
      groups.get(key).models.push({ id, name: visibleNames.get(id) ?? model.name, unavailable: !visibleNames.has(id) })
    }
    return [...groups.values()].map(group => ({
      ...group, unavailable: group.models.every(model => model.unavailable)
    }))
  })
}

// The series filter bounds selection; combination structure comes from the shared catalog.
export function buildModelSelectionTree(groups, combinations = [], definition) {
  const included = new Set()
  const fullGroups = completeSubseriesGroups(groups, definition)
  const sections = combinations.flatMap(combination => {
    const names = new Set(combination.sub_series)
    const members = fullGroups.filter(group => names.has(group.subseriesName))
    const selectable = members.filter(group => !group.unavailable)
    if (!selectable.length) return []
    const markets = new Set(members.map(group => group.market))
    if (markets.has('China') && markets.has('Oversea')) {
      const availableMarkets = new Set(selectable.map(group => group.market))
      if (!availableMarkets.has('China') || !availableMarkets.has('Oversea')) return []
    }
    selectable.forEach(group => included.add(group.key))
    return [{
      key: JSON.stringify(['combination', combination.name]),
      label: combination.name, combination: true, subseriesCount: names.size,
      groups: members.map(group => ({ ...group, key: JSON.stringify([combination.name, group.key]) }))
    }]
  })
  // Keep unclassified models registered for selected labels and available through search.
  // When combinations exist, omit their standalone headings from the initial view.
  const remaining = groups.filter(group => !included.has(group.key)).map(group => ({
    ...group, searchOnly: sections.length > 0 && !group.subseriesName
  }))
  if (remaining.length) sections.push({ key: 'standalone', groups: remaining })
  return sections
}

export function filterModelSelectionTree(sections, query) {
  const q = query.trim().toLowerCase()
  if (!q) return sections
  return sections.map(section => ({ ...section, groups: section.groups.map(group => ({
    ...group,
    models: group.models.filter(model => section.label?.toLowerCase().includes(q) || group.label.toLowerCase().includes(q) || model.name.toLowerCase().includes(q))
  })).filter(group => group.models.length) })).filter(section => section.groups.length)
}

// Element Plus registers options by value. Register each model exactly once even
// when it belongs to overlapping combinations; other occurrences share its selection.
export function primaryModelOccurrences(sections, isExpanded) {
  const fallback = new Map(), visible = new Map()
  for (const section of sections) for (const group of section.groups) for (const model of group.models) {
    if (model.unavailable) continue
    if (!fallback.has(model.id)) fallback.set(model.id, group.key)
    if ((!section.combination || isExpanded(section)) && isExpanded(group) && !visible.has(model.id)) visible.set(model.id, group.key)
  }
  return new Map([...fallback].map(([id, key]) => [id, visible.get(id) ?? key]))
}
