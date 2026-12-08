import test from 'node:test'
import assert from 'node:assert/strict'
import { answerBlocks, compactAnswerBlocks } from '../src/utils/knowledgeAnswerTable.js'
import { answerPreviewText } from '../src/utils/knowledgeNames.js'

test('plain answers preserve lines and a pipe without a table divider', () => {
  const text = '实测 52 分钟。\n\n条件 A | B\n<em>原文</em>'
  assert.deepEqual(answerBlocks(text), [{ type: 'text', text }])
})

test('structured answers keep prose, cells, blank values and escaped pipes', () => {
  assert.deepEqual(answerBlocks('实测时长\n\n| 模式 | 时长 |\n| --- | :---: |\n| A\\|B | 52 分钟 |\n| C | |\n\n测试条件'), [
    { type: 'text', text: '实测时长' },
    { type: 'table', columns: ['模式', '时长'], rows: [['A|B', '52 分钟'], ['C', '']] },
    { type: 'text', text: '测试条件' },
  ])
})

test('malformed table remains visible as text', () => {
  const text = '| 模式 | 时长 |\n| --- | --- |\n| A | 52 | 额外值 |'
  assert.deepEqual(answerBlocks(text), [{ type: 'text', text }])
})

test('compact runtime results open with the table and retain context below it', () => {
  const text = 'V9BAT 实测 52 分钟。\n\n国内和海外 V10 均不搭配 V8BAT。\n\n| 探头 | 原表行 | 实测时长 |\n| --- | --- | --- |\n| S1-6PV | 便携机台第 50 行 | 52 分钟 |\n\n关机充电 160 分钟。'
  const { blocks, context } = compactAnswerBlocks(text)
  assert.deepEqual(blocks, [
    { type: 'table', columns: ['探头', '实测时长'], rows: [['S1-6PV', '52 分钟']] },
    { type: 'text', text: '关机充电 160 分钟。' },
  ])
  assert.match(context[0].text, /V8BAT/)
  assert.equal(context[1].text, '便携机台第 50 行')
  assert.deepEqual(answerBlocks(text)[1].columns, ['探头', '原表行', '实测时长'])
  assert.deepEqual(compactAnswerBlocks('52 分钟。'), { blocks: [{ type: 'text', text: '52 分钟。' }], context: [] })
})

test('runtime previews read one shared format from either archive table layout', () => {
  const iq = 'V5IQ 是 VINNO 5 的升级版。\n\n| 电池 | 探头 | 模式 | 实测时长 |\n| --- | --- | --- | --- |\n| V9BAT | F2-5CP | B | 73分钟 |\n| V9BAT | 无探头 | 冻结 | 92 分钟 |\n| V9BAT | F2-5CP | 冻结 | 88分钟 |'
  const configured = '按当前配置匹配的 V8BAT 实测。\n\n| 市场 | 电池 | 探头 | 模式 | 实测 |\n| --- | --- | --- | --- | --- |\n| 国内 | V8BAT | G1-4P | B | 49分钟 |\n| 海外 | V8BAT | G1-4P | B | 49 分钟 |\n| 国内 | V8BAT | G1-4P | CF | 47分钟 |'
  assert.equal(answerPreviewText({ answer_text: iq }), '采用 V9BAT 实测，实时扫查约 73 分钟，冻结约 88 分钟')
  assert.equal(answerPreviewText({ answer_text: configured }), '采用 V8BAT 实测，实时扫查约 47 分钟，冻结缺实测')
  assert.equal(compactAnswerBlocks(configured).blocks[0].type, 'table')
  assert.equal(compactAnswerBlocks(configured).context[0].text, '按当前配置匹配的 V8BAT 实测。')
  assert.equal(answerPreviewText({ answer_text: 'Cart-F 内置 V30155。\n\n| 物料 | 数量 |\n| --- | --- |\n| V30155 | 1 |' }), 'Cart-F 内置 V30155。')
})

test('runtime previews aggregate across probes independently for scanning and freezing', () => {
  const text = '| 电池 | 探头 | 模式 | 实测时长 | 测试条件 |\n| --- | --- | --- | --- | --- |\n| V9BAT | S1-6PV | B模式 | 52分钟 | 关机余量（原表值） 0.07 |\n| V9BAT | S1-6PV | B模式 | 60分钟 | 关机余量 0% |\n| V9BAT | G1-4P | B | 73分钟 | 未注明放电终点 |\n| V9BAT | X4-12L | 冻结 | 54分钟 | — |\n| V9BAT | 无探头 | 冻结 | 50分钟 | — |'
  assert.equal(answerPreviewText({ answer_text: text }), '采用 V9BAT 实测，实时扫查约 52 分钟，冻结约 54 分钟')
})
