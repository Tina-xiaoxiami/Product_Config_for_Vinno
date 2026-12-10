function sameApplications(left = [], right = []) {
  const a = new Set(left || [])
  const b = new Set(right || [])
  return a.size === b.size && [...a].every(name => b.has(name))
}

export function matchesProbeDifference(cell, filter) {
  const filters = Array.isArray(filter) ? filter : [filter].filter(Boolean)
  if (!cell || !filters.length) return false
  return (cell.records || [cell]).some(rule => {
    if (filters.includes('override') && !rule.has_override) return false
    if (!filters.includes('value')) return true
    return rule.defined_status !== rule.current_status ||
      ['includes', 'excludes', 'tender'].some(key =>
        !sameApplications(rule['defined_' + key], rule['current_' + key]))
  })
}
