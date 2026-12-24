import { expect, test } from '@playwright/test'

test('unclassified models are visible without searching across both markets', async ({ page }) => {
  const series = [{id: 1, name: 'Test-China'}, {id: 2, name: 'Test-Oversea'}]
  const groups = [{name: '国内', model_ids: [11]}, {name: '海外', model_ids: [21]}]
  const catalog = series.flatMap(({id, name}) => [
    {id: id * 10 + 1, series_id: id, series: name, name: 'Standard ' + id, sub_series: [groups[id-1].name]},
    {id: id * 10 + 2, series_id: id, series: name, name: 'New ' + id, sub_series: []}
  ])
  await page.addInitScript(() => localStorage.setItem('config_series_selection', JSON.stringify({selected_ids: [1, 2]})))
  await page.route('**/api/**', route => {
    const url = new URL(route.request().url())
    const data = {
      '/api/series': {items: series},
      '/api/models': {items: catalog.filter(m => m.series_id === Number(url.searchParams.get('series_id')))},
      '/api/models/subseries': {catalog, groups, combinations: groups.map(g => ({name: g.name + '组合', sub_series: [g.name]}))},
      '/api/config/rows': {items: [], total: 0}
    }
    const fallback = url.pathname.includes('/drafts/batch/current/') ? {exists: true, batch: {id: 'fixture'}, drafts: []} : {}
    return route.fulfill({json: data[url.pathname] || fallback})
  })
  await page.goto('/config')
  const selector = page.locator('.select-all-wrapper').nth(1)
  await expect(selector.getByRole('combobox')).toBeEnabled()
  await selector.locator('.el-select__wrapper').click()
  const menu = page.locator('.el-popper.model-select-dropdown:visible')
  await expect(menu.getByText('国内组合', {exact: true})).toBeVisible()
  const china = menu.getByText('Test-China / 其他机型', {exact: true})
  const first = menu.getByText('New 1', {exact: true})
  const second = menu.getByText('New 2', {exact: true})
  await expect(china).toBeVisible()
  await expect(menu.getByText('Test-Oversea / 其他机型', {exact: true})).toBeVisible()
  await expect(first).toBeVisible()
  await expect(second).toBeVisible()
  const diff = page.getByRole('button', {name: '仅差异项'})
  await expect(diff).toBeHidden()
  await first.click()
  await expect(menu.locator('.is-selected').filter({hasText: 'New 1'})).toHaveCount(1)
  await second.click()
  await expect(diff).toBeHidden()
  await china.click()
  await expect(first).toBeHidden()
  await expect(second).toBeVisible()
  await menu.getByPlaceholder('输入搜索型号...').fill('New 1')
  await expect(first).toBeVisible()
  await expect(second).toBeHidden()
  await expect(diff).toBeHidden()
  await page.evaluate(() => {
    window.sawModelProgress = new Promise(resolve => {
      function checkFrame() {
        const text = document.querySelector('.config-table-card .el-loading-text')
        if (text?.innerText === '正在更新机型配置…' && text.getBoundingClientRect().height > 0) {
          const popup = document.querySelector('.el-popper.model-select-dropdown')
          resolve(!popup || !popup.getClientRects().length || getComputedStyle(popup).visibility === 'hidden')
        } else if (document.querySelector('.toolbar').innerText.includes('仅差异项')) {
          resolve(false)
        } else requestAnimationFrame(checkFrame)
      }
      requestAnimationFrame(checkFrame)
    })
  })
  await page.locator('.toolbar-card').click({ position: { x: 5, y: 5 } })
  await expect(menu).toBeHidden()
  await expect(diff).toBeVisible()
  expect(await page.evaluate(() => window.sawModelProgress)).toBe(true)
  await expect(page.getByText('正在更新机型配置…')).toBeHidden()
})
