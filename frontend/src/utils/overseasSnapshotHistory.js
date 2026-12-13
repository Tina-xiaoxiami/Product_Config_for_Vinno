export function groupOverseasSnapshots(snapshots) {
  const bySource = new Map()
  for (const snapshot of [...snapshots].sort((left, right) => right.id - left.id)) {
    const key = snapshot.source_document_id == null ? `snapshot:${snapshot.id}` : `source:${snapshot.source_document_id}`
    if (!bySource.has(key)) bySource.set(key, { key, snapshots: [] })
    bySource.get(key).snapshots.push(snapshot)
  }
  return [...bySource.values()].map(group => ({
    ...group,
    latestPublished: group.snapshots.find(snapshot => snapshot.status === 'active')
      ?? group.snapshots.find(snapshot => snapshot.status === 'superseded')
  }))
}

export function visibleOverseasSnapshots(groups, showAll, hiddenIds) {
  return groups.flatMap(group => showAll ? group.snapshots : group.latestPublished ? [group.latestPublished] : [])
    .filter(snapshot => snapshot.status !== 'superseded' || !hiddenIds.includes(String(snapshot.id)))
    .sort((left, right) => right.id - left.id)
}
