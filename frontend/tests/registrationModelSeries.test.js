import assert from 'node:assert/strict'
import test from 'node:test'
import { groupRegistrationModelsBySeries } from '../src/utils/registrationModelSeries.js'

test('registration series keep variants together and retain each model once', () => {
  const names = ['VINNO 5PRO', 'VINNO 11E', 'VINNO Max', 'ULTIMUS 10E Super',
    'VINNO 10', 'VINNO 11', 'ULTIMUS 9S', 'VINNO 10P', 'eZono5000', 'ULTIMUS Elite']
  const models = names.map(model_name => ({ model_name, model_key: model_name.toLowerCase() }))
  const groups = groupRegistrationModelsBySeries(models)

  assert.deepEqual(groups.map(({ label, models }) => [label, models.map(model => model.model_name)]), [
    ['VINNO 11 系列', ['VINNO 11E', 'VINNO 11']],
    ['VINNO 10 系列', ['VINNO 10', 'VINNO 10P']],
    ['VINNO 5 系列', ['VINNO 5PRO']],
    ['VINNO 其他型号', ['VINNO Max']],
    ['ULTIMUS 10 系列', ['ULTIMUS 10E Super']],
    ['ULTIMUS 9 系列', ['ULTIMUS 9S']],
    ['ULTIMUS 其他型号', ['ULTIMUS Elite']],
    ['其他型号', ['eZono5000']]
  ])
})
