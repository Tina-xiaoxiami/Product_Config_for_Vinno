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
