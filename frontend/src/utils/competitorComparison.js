export function competitorComparisonUrl(model) {
  const series = [model?.comparison_series, model?.name]
    .find(value => typeof value === 'string' && value.trim())
  if (!series) return ''
  const url = new URL('http://127.0.0.1:3007/comparison')
  url.searchParams.set('internalModel', series.trim())
  return url.href
}
