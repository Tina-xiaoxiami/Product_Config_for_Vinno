export function registrationModelOptions(rows, countries, key = 'model_key') {
  const names = new Map()
  for (const row of rows) {
    if (countries.includes(row.country_code) && !names.has(row[key])) {
      names.set(row[key], { key: row[key], name: row.model_name })
    }
  }
  return [...names.values()].sort((a, b) => a.name.localeCompare(b.name, 'zh-CN', { numeric: true }))
}

export function registrationComparisonKey(name) {
  return name.normalize('NFKC').replace(/\s+/g, ' ').trim().toLowerCase().replace(/^vinno /, '')
}

export function registrationComparisonSeriesOptions(rows, definitions, baseCountry, comparisonCountry) {
  if (!comparisonCountry) return []
  const targetModels = rows.filter(row => row.country_code === comparisonCountry)
  const pairModels = rows.filter(row => row.country_code === baseCountry || row.country_code === comparisonCountry)
  return registrationSeriesOptions(pairModels, definitions, targetModels)
}

export function registrationSeriesOptions(rows, definitions, targetModels = rows) {
  const targetKeys = new Set(targetModels.map(row => row.comparison_key))
  const pairKeys = new Set(rows.map(row => row.comparison_key))
  const series = new Map()

  for (const definition of definitions) {
    const keys = definition.target_models.map(registrationComparisonKey)
    if (keys.some(key => targetKeys.has(key))) {
      series.set(definition.source_name, {
        source_name: definition.source_name,
        keys: new Set(keys.filter(key => pairKeys.has(key)))
      })
    }
  }
  for (const model of targetModels) {
    if (model.tracking_scope_status !== 'needs_review' || !/series|系列/i.test(model.model_name)) continue
    const name = model.model_name
    if (!series.has(name)) series.set(name, { source_name: name, keys: new Set() })
    series.get(name).keys.add(model.comparison_key)
  }
  return [...series.values()]
}
