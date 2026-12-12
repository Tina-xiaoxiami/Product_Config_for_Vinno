export function competitorComparisonUrl(subseries) {
  if (typeof subseries !== 'string' || !subseries.trim()) return ''
  const url = new URL('http://127.0.0.1:3007/comparison')
  url.searchParams.set('subseries', subseries.trim())
  return url.href
}
