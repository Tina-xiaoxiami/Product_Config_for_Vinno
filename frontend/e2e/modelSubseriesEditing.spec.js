import { expect, test } from '@playwright/test'

test.use({ actionTimeout: 8000 })

test('model editing can add and remove groups without changing its parent series', async ({ page }) => {
  const url = '/api/models/subseries'
  const original = await (await page.request.get(url)).json()
  const model = original.catalog.find(item => item.name === 'VINNO 10')
  const peer = original.catalog.find(item => item.name === 'VINNO 6')
  const groups = original.groups.map(group => ({ name: group.name, series: group.series, models: group.models }))
  const oldGroup = '型号编辑测试原分组'
  const newGroup = '型号编辑测试目标分组'
  const seeded = await page.request.put(url, { data: {
    revision: original.revision,
    groups: [...groups,
      { name: oldGroup, series_names: [model.series], model_ids: [model.id, peer.id], models: [] },
      { name: newGroup, series_names: [model.series], model_ids: [peer.id], models: [] },
    ],
  } })
  expect(seeded.ok(), await seeded.text()).toBe(true)
  try {
    await page.goto('/models')
    const row = page.getByRole('row').filter({ has: page.getByRole('cell', { name: model.name, exact: true }) })
    await row.getByRole('button', { name: '编辑', exact: true }).click()
    const editor = page.getByRole('dialog', { name: '编辑型号' })
    await expect(editor.getByText(oldGroup, { exact: true })).toBeVisible()
    const controls = editor.getByRole('combobox', { name: '所属子系列', exact: true })
    const dropdownId = await controls.getAttribute('aria-controls')
    const options = page.locator(`#${dropdownId}`)
    await controls.press('ArrowDown')
    await expect(options.getByRole('option', { name: 'ULTIMUS', exact: true })).toHaveCount(0)
    await options.getByRole('option', { name: newGroup, exact: true }).click()
    await options.getByRole('option', { name: oldGroup, exact: true }).click()
    await editor.getByRole('button', { name: '取消', exact: true }).click()
    const confirmation = page.getByRole('dialog', { name: '未保存的修改', exact: true })
    await confirmation.getByRole('button', { name: '继续编辑' }).click()
    await expect(editor.getByText(newGroup, { exact: true })).toBeVisible()
    await expect(editor.getByText(oldGroup, { exact: true })).toHaveCount(0)
    const nameField = editor.getByRole('textbox', { name: '型号名称' })
    await nameField.fill(model.name + ' 测试改名')
    await editor.getByRole('button', { name: '保存', exact: true }).click()
    await expect(page.getByText('型号名称和所属子系列请分开保存', { exact: true })).toBeVisible()
    await expect(editor).toBeVisible()
    await nameField.fill(model.name)


    const subseriesSaved = page.waitForResponse(response =>
      response.url().endsWith(url) && response.request().method() === 'PUT', { timeout: 10000 })
    await editor.getByRole('button', { name: '保存', exact: true }).click()
    const response = await subseriesSaved
    expect(response.ok(), await response.text()).toBe(true)
    const saved = await response.json()
    await expect(editor).not.toBeVisible()
    await expect(row.getByText(newGroup, { exact: true })).toBeVisible()
    await expect(row.getByText(oldGroup, { exact: true })).toHaveCount(0)
    expect(saved.groups.find(group => group.name === oldGroup).model_ids).toEqual([peer.id])
    expect(saved.groups.find(group => group.name === newGroup).model_ids.sort()).toEqual([model.id, peer.id].sort())
    expect(saved.catalog.find(item => item.id === model.id).series_id).toBe(model.series_id)
  } finally {
    const latest = await (await page.request.get(url)).json()
    const restored = await page.request.put(url, { data: { revision: latest.revision, groups } })
    expect(restored.ok(), await restored.text()).toBe(true)
  }
})
