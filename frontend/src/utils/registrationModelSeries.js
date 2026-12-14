const brands = ['VINNO', 'ULTIMUS']

export function groupRegistrationModelsBySeries(models) {
  const groups = new Map()
  for (const model of models) {
    const match = /^(VINNO|ULTIMUS)(?:\s*(\d+)|\s|$)/i.exec(model.model_key)
    const brand = match?.[1].toUpperCase()
    const number = match?.[2]
    const key = brand ? `${brand.toLowerCase()}-${number || 'other'}` : 'other'
    if (!groups.has(key)) {
      const label = number ? `${brand} ${number} 系列` : [brand, '其他型号'].filter(Boolean).join(' ')
      groups.set(key, { key, label, brandOrder: brand ? brands.indexOf(brand) : brands.length,
        number: Number(number || 0), models: [] })
    }
    groups.get(key).models.push(model)
  }
  return [...groups.values()].sort((left, right) => left.brandOrder - right.brandOrder || right.number - left.number)
}
