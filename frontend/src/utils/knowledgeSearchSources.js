function sourceLanguage(source) {
  const title = source.document_title || ''
  if (/[（(]\s*(中文|CN)\s*[）)]/i.test(title)) return '中文'
  if (/[（(]\s*(英文|EN)\s*[）)]/i.test(title)) return '英文'
  if (/\p{Script=Han}/u.test(source.excerpt || '')) return '中文'
  return /[a-z]{3}/i.test(source.excerpt || '') ? '英文' : '原文'
}

export function groupKnowledgeSearchSources(candidates) {
  const groups = new Map()
  for (const citation of candidates) {
    const { document_type, product_series, software_version, market, country } = citation
    const hasVersionScope = document_type === 'release_note' && product_series && software_version
    const key = hasVersionScope
      ? JSON.stringify([product_series.trim().toLowerCase(), software_version, market || 'unspecified', country || ''])
      : `source:${citation.chunk_id}`
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key).push({ language: sourceLanguage(citation), citation })
  }

  return Array.from(groups, ([key, sources]) => {
    const chinese = sources.filter(item => item.language === '中文')
    const otherSources = chinese.length ? sources.filter(item => item.language !== '中文') : []
    const visible = chinese.length ? chinese : sources
    return { key, visibleSources: visible.map(item => item.citation), otherSources, sources: [...visible, ...otherSources] }
  })
}
