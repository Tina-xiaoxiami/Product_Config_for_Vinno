import assert from 'node:assert/strict'
import test from 'node:test'
import { groupOverseasSnapshots, visibleOverseasSnapshots } from '../src/utils/overseasSnapshotHistory.js'

const snapshots = [
  { id: 1, source_document_id: 88, status: 'superseded' },
  { id: 7, source_document_id: 130, status: 'draft' },
  { id: 5, source_document_id: 88, status: 'superseded' },
  { id: 6, source_document_id: 130, status: 'active' },
  { id: 8, source_document_id: 200, status: 'draft' }
]

test('the comparison defaults to one published snapshot per original document', () => {
  const history = groupOverseasSnapshots(snapshots)
  assert.deepEqual(visibleOverseasSnapshots(history, false, []).map(item => item.id), [6, 5])
  assert.deepEqual(visibleOverseasSnapshots(history, true, []).map(item => item.id), [8, 7, 6, 5, 1])
  assert.deepEqual(history.find(group => group.latestPublished?.id === 5).snapshots.map(item => item.id), [5, 1])
  assert.deepEqual(history.map(group => [group.latestPublished?.id, group.versionNumber]), [
    [undefined, null], [6, 2], [5, 1]
  ])
})

test('hiding history remains reversible and the active snapshot always stays available', () => {
  const history = groupOverseasSnapshots(snapshots)
  assert.deepEqual(visibleOverseasSnapshots(history, false, ['5', '6']).map(item => item.id), [6])
  assert.deepEqual(visibleOverseasSnapshots(history, true, ['5']).map(item => item.id), [8, 7, 6, 1])
  assert.deepEqual(visibleOverseasSnapshots(history, false, []).map(item => item.id), [6, 5])
})

test('publishing a new revision keeps the number of the original document', () => {
  const history = groupOverseasSnapshots([
    ...snapshots.map(snapshot => snapshot.id === 6 ? { ...snapshot, status: 'superseded' } : snapshot),
    { id: 9, source_document_id: 88, status: 'active' }
  ])
  assert.deepEqual(history.filter(group => group.latestPublished).map(group => [
    group.latestPublished.id, group.versionNumber
  ]), [[9, 1], [6, 2]])
})
