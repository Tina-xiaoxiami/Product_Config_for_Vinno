import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { competitorComparisonUrl } from '../src/utils/competitorComparison.js'

test('comparison opens the selected shared subseries in the workbench', () => {
  const url = new URL(competitorComparisonUrl(' V10系-国内 & Plus/#? '))
  assert.equal(url.origin, 'http://127.0.0.1:3007')
  assert.equal(url.pathname, '/comparison')
  assert.deepEqual([...url.searchParams], [['subseries', 'V10系-国内 & Plus/#?']])
  assert.equal(url.hash, '')
})

test('a model row, an empty value, and a missing value do not create comparison destinations', () => {
  for (const scope of [null, undefined, { name: 'VINNO 10' }, ' ']) {
    assert.equal(competitorComparisonUrl(scope), '')
  }
})

test('the model toolbar offers comparison only for a selected subseries', () => {
  const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
  const link = read('../src/components/CompetitorComparisonLink.vue')
  assert.match(link, /target="_blank"/)
  assert.match(link, /rel="noopener noreferrer"/)
  assert.match(link, /competitorComparisonUrl\(props.subseries\)/)
  assert.match(read('../src/views/Models.vue'), /<CompetitorComparisonLink v-if="currentGroup\?\.subseries" :subseries="currentGroup.subseries"/)
  assert.doesNotMatch(read('../src/components/KnowledgeFeatureDetail.vue'), /CompetitorComparisonLink/)
})
