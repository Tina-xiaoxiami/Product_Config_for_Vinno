import test from 'node:test'
import assert from 'node:assert/strict'
import { formatProbeSupport } from '../src/utils/probeSupport.js'

test('positive application scope stays explicit across regular and POC display changes', () => {
  const rule = { status:'conditional', includes:['甲状腺'], apps:['甲状腺','乳腺'], knownApps:['甲状腺','乳腺','神经'] }
  assert.equal(formatProbeSupport(rule), '仅支持：甲状腺')
  assert.equal(formatProbeSupport({...rule, apps:['神经']}), '当前应用范围无支持项')
  assert.equal(formatProbeSupport({...rule, includes:['不存在']}), '待核对限定应用：不存在')
  assert.equal(formatProbeSupport({...rule, tender:['甲状腺']}), '仅招标：甲状腺')
})

test('a separate tender exception remains visible beside the restricted standard applications', () => {
  const rule = { status:'conditional', includes:['甲状腺'], tender:['腹部'], apps:['甲状腺','腹部'] }
  assert.equal(formatProbeSupport(rule), '仅支持：甲状腺 / 仅招标：腹部')
  assert.equal(formatProbeSupport({...rule, apps:['腹部'], knownApps:['甲状腺','腹部']}), '仅招标：腹部')
})
