export function groupOverseasSnapshots(snapshots) {
  const bySource = new Map()
  for (const snapshot of [...snapshots].sort((left, right) => right.id - left.id)) {
    const key = snapshot.source_document_id == null ? `snapshot:${snapshot.id}` : `source:${snapshot.source_document_id}`
    if (!bySource.has(key)) bySource.set(key, { key, snapshots: [] })
    bySource.get(key).snapshots.push(snapshot)
  }
  const groups = [...bySource.values()].map(group => {
    const published = group.snapshots.filter(snapshot => ['active', 'superseded'].includes(snapshot.status))
    return {
      ...group,
      latestPublished: published.find(snapshot => snapshot.status === 'active') ?? published[0],
      firstPublishedId: published.at(-1)?.id,
      versionNumber: null
    }
  })
  // Compare-view preferences and later revisions do not change the original document's number.
  groups.filter(group => group.latestPublished)
    .sort((left, right) => left.firstPublishedId - right.firstPublishedId)
    .forEach((group, index) => { group.versionNumber = index + 1 })
  return groups
}

export function visibleOverseasSnapshots(groups, showAll, hiddenIds) {
  return groups.flatMap(group => showAll ? group.snapshots : group.latestPublished ? [group.latestPublished] : [])
    .filter(snapshot => snapshot.status !== 'superseded' || !hiddenIds.includes(String(snapshot.id)))
    .sort((left, right) => right.id - left.id)
}
