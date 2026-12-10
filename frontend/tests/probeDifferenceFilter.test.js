import test from 'node:test'
import assert from 'node:assert/strict'
import { matchesProbeDifference } from '../src/utils/probeDifferences.js'

test('model overrides and definition/current differences are independent cell filters', () => {
  const common = {defined_status:'conditional', current_status:'conditional', defined_excludes:['A','B'], current_excludes:['B','A']}
  assert.equal(matchesProbeDifference({records:[common]}, 'value'), false)
  assert.equal(matchesProbeDifference({records:[{...common,has_override:true}]}, 'override'), true)
  assert.equal(matchesProbeDifference({records:[common,{...common,current_tender:['B']}]}, 'value'), true)
  assert.equal(matchesProbeDifference({records:[{...common,current_includes:['B']}]}, 'value'), true)
  assert.equal(matchesProbeDifference({records:[{...common,current_status:'pending'}]}, 'override'), false)
})
