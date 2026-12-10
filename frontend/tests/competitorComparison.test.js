import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { competitorComparisonUrl, competitorMaterialLibraryUrl } from '../src/utils/competitorComparison.js'

test('comparison uses the backend identity and preserves the selected model', () => {
  const model = Object.freeze({ id: 10, name: 'VINNO 10 PLUS', comparison_series: 'VINNO 10' })
  const url = new URL(competitorComparisonUrl(model))
  assert.equal(url.origin, 'http://127.0.0.1:3007')
  assert.equal(url.pathname, '/comparison')
  assert.equal(url.searchParams.get('internalModel'), 'VINNO 10')
  assert.equal(model.name, 'VINNO 10 PLUS')
})

test('other models retain their actual code and safely encode query characters', () => {
  for (const name of ['VINNO 5', 'ULTIMUS 8E-RUA', '型号 & Plus/#?']) {
    const url = new URL(competitorComparisonUrl({ name, comparison_series: ' ' }))
    assert.equal(url.searchParams.get('internalModel'), name)
    assert.equal(url.searchParams.size, 1)
    assert.equal(url.hash, '')
  }
})

test('comparison has no destination without a valid selected model', () => {
  for (const model of [null, undefined, {}, { name: ' ' }, { name: 123, comparison_series: false }]) {
    assert.equal(competitorComparisonUrl(model), '')
  }
})

test('both entry points reuse the new-tab link with no opener access', () => {
  const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
  const link = read('../src/components/CompetitorComparisonLink.vue')
  const models = read('../src/views/Models.vue')
  const detail = read('../src/components/KnowledgeFeatureDetail.vue')
  assert.match(link, /v-if="href"/)
  assert.match(link, /target="_blank"/)
  assert.match(link, /rel="noopener noreferrer"/)
  assert.match(link, /competitorComparisonUrl\(props.model\)/)
  assert.match(models, /<CompetitorComparisonLink :model="row"/)
  assert.match(detail, /<CompetitorComparisonLink :model="selectedModel"/)
  assert.match(detail, /scopedModels.value.find\(model => model.id === scope.product_model_id\)/)
})

test('product material lookup opens the shared catalog from both workspaces', () => {
  assert.equal(competitorMaterialLibraryUrl('localhost'), 'http://localhost:3007/material-library')
  assert.equal(competitorMaterialLibraryUrl('example.invalid'), 'http://127.0.0.1:3007/material-library')
  const read = path => readFileSync(new URL(path, import.meta.url), 'utf8')
  for (const page of ['ReleaseWorkspace', 'KnowledgeHub']) {
    assert.ok(read(`../src/views/${page}.vue`).includes('<CompetitorMaterialLibrary />'))
  }
  assert.match(read('../src/components/CompetitorMaterialLibrary.vue'), /<iframe[^>]+:src="catalogUrl"/)
})
