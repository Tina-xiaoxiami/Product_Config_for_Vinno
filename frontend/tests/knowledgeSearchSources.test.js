import assert from 'node:assert/strict'
import test from 'node:test'
import { groupKnowledgeSearchSources } from '../src/utils/knowledgeSearchSources.js'

const source = (id, fields = {}) => ({
  chunk_id: id, document_id: id, document_type: 'release_note',
  document_title: 'V10 Release Note', product_series: 'V10',
  software_version: '1.14.40', market: 'domestic', country: 'CN',
  source_ref: '第10页', excerpt: 'Convex array enhancement', ...fields
})

test('same-scope bilingual notes share one card with Chinese first and both citations', () => {
  const english = source(57)
  const chinese = source(65, { document_title: 'V10系列Release Note', excerpt: '凸阵穿刺增强优化', source_ref: '第11页' })
  const earlier = source(128, { software_version: '1.14.10', market: 'unspecified', country: null, excerpt: '扩展至凸阵探头' })
  const groups = groupKnowledgeSearchSources([earlier, english, chinese])
  assert.equal(groups.length, 2)
  assert.deepEqual(groups[1].visibleSources, [chinese])
  assert.deepEqual(groups[1].sources.map(item => [item.language, item.citation.source_ref]), [['中文', '第11页'], ['英文', '第10页']])
})

test('keeps market, country, model and unscoped documents separate', () => {
  const groups = groupKnowledgeSearchSources([
    source(1), source(2, { market: 'overseas' }), source(3, { country: 'US' }),
    source(4, { product_series: 'V10P' }), source(5, { product_series: null }),
    source(6, { product_series: null }), source(7, { document_type: 'whitepaper' })
  ])
  assert.equal(groups.length, 7)
  assert.equal(groups[0].visibleSources[0].document_id, 1)
})

test('retains every same-language passage and every original citation', () => {
  const chinese = source(1, { excerpt: '凸阵穿刺增强' })
  const english = source(2)
  const another = source(3, { excerpt: '仅适用于新硬件' })
  const [group] = groupKnowledgeSearchSources([chinese, english, another])
  assert.deepEqual(group.visibleSources, [chinese, another])
  assert.deepEqual(group.sources.map(item => item.citation.document_id), [1, 3, 2])
})
