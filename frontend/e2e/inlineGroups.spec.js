import { expect, test } from '@playwright/test'

test('inline group names, series references and membership survive reload', async ({ page }) => {
  page.setDefaultTimeout(5000)
  const api = '/api/models/subseries'
  const read = async () => (await page.request.get(api)).json()
  const original = await read()
  const series = original.series.find(item => item.name === '国内')
  const groups = original.groups.map(({ name, series, models }) => ({ name, series, models }))
  const combinations = original.combinations.map(({ name, sub_series }) => ({ name, sub_series }))
  const seed = await page.request.put(api, { data: { revision: original.revision,
    groups: [...groups, { name: '目标', series: '国内', models: ['VINNO 6'] }] } })
  expect(seed.ok()).toBeTruthy()
  const button = name => page.getByRole('button', { name, exact: true }).first()
  const rename = async (kind, old, name) => {
    await button('重命名' + kind + ' ' + old).click()
    const field = page.getByRole('textbox', { name: kind + '新名称', exact: true })
    await field.fill(name)
    await field.press('Enter')
    await expect(button('重命名' + kind + ' ' + name)).toBeEnabled()
  }
  try {
    await page.goto('/models')
    await rename('组合', 'V系列与ULTIMUS', '测试组合')
    await rename('子系列', 'V10与V6', '改名分组')
    expect((await read()).combinations[0].sub_series).toContain('改名分组')
    await rename('系列', '国内', '国内改名')
    await page.locator('.group-node').getByText('目标', { exact: true }).click()
    const add = page.getByRole('combobox', { name: '添加已有机型' })
    await page.getByText('＋ 添加已有机型').click()
    await page.getByRole('option', { name: /VINNO 10/ }).click()
    await add.press('Escape')
    await button('添加 (1)').click()
    const row = page.getByRole('row').filter({ hasText: 'VINNO 10' })
    const select = row.getByRole('combobox', { name: /所属子系列/ })
    await select.press('ArrowDown')
    await page.getByRole('option', { name: '改名分组' }).click()
    expect((await read()).groups[0].model_ids).toContain(10)
    await page.locator('.model-result-count').click()
    await expect.poll(async () => (await read()).groups[0].model_ids).toEqual([11])
    await page.reload()
    await expect(row).toContainText('目标')
    await expect(row).toContainText('国内改名')
    await expect(row).not.toContainText('改名分组')
  } finally {
    const reset = await page.request.put('/api/series/' + series.id, { data: { name: '国内' } })
    expect(reset.ok()).toBeTruthy()
    const restored = await page.request.put(api, { data: { revision: (await read()).revision, groups, combinations } })
    expect(restored.ok()).toBeTruthy()
  }
})
