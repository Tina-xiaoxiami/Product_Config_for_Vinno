import test from 'node:test'
import assert from 'node:assert/strict'
import { answerBlocks, compactAnswerBlocks } from '../src/utils/knowledgeAnswerTable.js'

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
