import assert from 'node:assert/strict'
import test from 'node:test'
import { compareRegistrationScopeProbes, registrationScopeLabel } from '../src/utils/registrationScopeComparison.js'

const probe = (probe_model, registration_status = 'registered') => ({ probe_model, registration_status })

test('registration comparison distinguishes missing rows and registration status changes', () => {
  const before = [probe('Ｆ2-5C'), probe('F2-5C'), probe('F4-9E'), probe('A1'), probe('P1')]
  const after = [probe('f2-5c'), probe('F4-9E', 'unregistered'), probe('P1'), probe('B1', 'unregistered')]
  const result = compareRegistrationScopeProbes(before, after)
  assert.equal(result.registeredBefore, 4)
  assert.equal(result.registeredAfter, 2)
  assert.deepEqual(result.changes, [
    { key: 'a1', probe: 'A1', before: 'registered', after: null, change: 'removed' },
    { key: 'b1', probe: 'B1', before: null, after: 'unregistered', change: 'added' },
    { key: 'f4-9e', probe: 'F4-9E', before: 'registered', after: 'unregistered', change: 'status' }
  ])
})

test('registration scope labels distinguish a missing model from a discontinued certificate', () => {
  assert.equal(registrationScopeLabel({
    registration_number: 'CN-2', version_no: 3, published_at: '2026-08-21 14:02:15',
    status: 'superseded', is_enabled: false, registration_model_id: null
  }), 'CN-2 · 第 3 版 · 发布 2026-08-21 · 历史版本 · 证书已停用 · 该版未列型号')
})
