export function registrationScopeLabel(scope) {
  const date = scope.effective_date
    ? `生效 ${scope.effective_date}`
    : scope.published_at ? `发布 ${scope.published_at.slice(0, 10)}` : '日期未标注'
  const status = [scope.status === 'superseded' ? '历史版本' : '当前版本']
  if (!scope.is_enabled) status.push('证书已停用')
  if (!scope.registration_model_id) status.push('该版未列型号')
  return [scope.registration_number || scope.package_name, `第 ${scope.version_no} 版`, date, ...status].join(' · ')
}

const probeKey = name => name.normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase()
const countRegistered = rows => [...rows.values()].filter(row => row.registration_status === 'registered').length

export function compareRegistrationScopeProbes(before, after) {
  const oldRows = new Map(before.map(row => [probeKey(row.probe_model), row]))
  const newRows = new Map(after.map(row => [probeKey(row.probe_model), row]))
  const keys = new Set([...oldRows.keys(), ...newRows.keys()])
  const changes = []
  for (const key of keys) {
    const oldProbe = oldRows.get(key)
    const newProbe = newRows.get(key)
    if (oldProbe?.registration_status === newProbe?.registration_status) continue
    changes.push({
      key,
      probe: newProbe?.probe_model || oldProbe.probe_model,
      before: oldProbe?.registration_status ?? null,
      after: newProbe?.registration_status ?? null,
      change: !oldProbe ? 'added' : !newProbe ? 'removed' : 'status'
    })
  }
  return {
    changes: changes.sort((a, b) => a.probe.localeCompare(b.probe, 'zh-CN', { numeric: true })),
    registeredBefore: countRegistered(oldRows),
    registeredAfter: countRegistered(newRows)
  }
}
