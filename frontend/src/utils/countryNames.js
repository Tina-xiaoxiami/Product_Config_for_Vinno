const regionNames = typeof Intl.DisplayNames === 'function'
  ? new Intl.DisplayNames(['zh-CN'], { type: 'region' })
  : null

// Preserve the source code when it has no recognized Chinese region name.
export function formatCountryCode(value) {
  const code = String(value ?? '').trim()
  if (!/^[A-Za-z]{2}$/.test(code) || !regionNames) return code
  const normalized = code.toUpperCase()
  if (normalized === 'ZZ') return code
  const name = regionNames.of(normalized)
  return name && name !== normalized ? `${name}（${code}）` : code
}

export const isOverseasNewAddress = code => typeof code === 'string' && /^[A-Z]{2}-NEW$/.test(code)

export function formatOverseasRegistrationCountry(code) {
  if (code === 'CE') return 'CE（欧盟）'
  if (!isOverseasNewAddress(code)) return formatCountryCode(code)
  const base = code.slice(0, 2)
  const name = regionNames?.of(base) || base
  return `${name}-新地址（${base}）`
}
