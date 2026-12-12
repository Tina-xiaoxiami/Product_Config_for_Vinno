import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { formatCountryCode, formatOverseasRegistrationCountry } from '../src/utils/countryNames.js'

test('country labels retain codes and provide Chinese region names', () => {
  assert.equal(formatCountryCode('AR'), '阿根廷（AR）')
  assert.equal(formatCountryCode('BR'), '巴西（BR）')
  assert.equal(formatCountryCode('ZZ'), 'ZZ')
  assert.equal(formatCountryCode(''), '')
})

test('overseas country selector and results use the same label while filtering by code', () => {
  const view = readFileSync(new URL('../src/views/RegistrationManage.vue', import.meta.url), 'utf8')
  assert.match(view, /formatOverseasRegistrationCountry\(country\.country_code\)/)
  assert.match(view, /:value="country\.country_code"/)
  assert.match(view, /formatOverseasRegistrationCountry\(scope\.row\.country_code\)/)
  assert.match(view, /v-model="overseasCountryCode"\s+clearable\s+filterable/)
})

test('new-address tracking has a separate selectable identity and label', () => {
  assert.equal(formatOverseasRegistrationCountry('TH'), '泰国（TH）')
  assert.equal(formatOverseasRegistrationCountry('TH-NEW'), '泰国-新地址（TH）')
  assert.equal(formatOverseasRegistrationCountry('CE'), 'CE（欧盟）')
})
