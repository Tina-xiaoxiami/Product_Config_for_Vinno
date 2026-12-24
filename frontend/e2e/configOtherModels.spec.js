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

for (const hasExistingChanges of [true, false]) {
  test(`exclude imported models from draft rows and totals, existing changes: ${hasExistingChanges}`, async ({ page }) => {
    const items = ['OnlyNew', 'Shared', 'ExistingCreate', 'Unchanged'].map((name, index) => ({
      id: index + 1, rd_name: name, ipn: String(index + 1), category: 'Optional Features',
      model_values: { 11: {final_config:'O'}, 12: {final_config:'X'} }
    }))
    const drafts = [1, 2].map(item_id => ({item_id, model_id: 12, change_type: 'create'}))
    if (hasExistingChanges) drafts.push(
      {item_id: 2, model_id: 11, change_type: 'update', field_name: 'final_config', old_value: 'X', new_value: 'O'},
      {item_id: 3, model_id: 11, change_type: 'create'}
    )
    await page.addInitScript(() => localStorage.setItem('config_series_selection', JSON.stringify({selected_ids: [1]})))
    await page.route('**/api/**', route => {
      const data = {
        '/api/series': {items: [{id: 1, name: 'Test'}]},
        '/api/models': {items: [{id: 11, name: 'Existing'}, {id: 12, name: 'Imported'}]},
        '/api/models/subseries': {groups: [], combinations: []},
        '/api/config/rows': {items, total: items.length},
        '/api/drafts/batch/current/1': {exists: true, batch: {id: 'fixture', imported_model_ids: [12]}, drafts}
      }
      return route.fulfill({json: data[new URL(route.request().url()).pathname] || {}})
    })
    await page.goto('/config')
    const selector = page.locator('.select-all-wrapper').nth(1)
    await expect(selector.getByRole('combobox')).toBeEnabled()
    await selector.locator('.el-select__wrapper').click()
    await page.locator('.el-popper.model-select-dropdown:visible').getByRole('button', {name: '全选', exact: true}).click()
    await page.locator('.toolbar-card').click({position:{x:5,y:5}})
    const bar = page.locator('.draft-bar')
    const grid = page.locator('.config-table-card')
    const checkbox = bar.getByRole('checkbox', {name: /排除新增机型/})
    await expect(grid.getByText('OnlyNew', {exact: true}).first()).toBeVisible()
    const control = bar.locator('.draft-exclude-models')
    await expect(bar).not.toHaveClass(/enter-active/)
    for (const [width, zoom] of [[1600, 1], [1600, 0.8], [900, 1]]) {
      await page.setViewportSize({width, height: 850})
      await page.evaluate(scale => { document.body.style.zoom = String(scale) }, zoom)
      await control.click({trial: true})
      const box = await control.boundingBox()
      const tags = bar.locator('.draft-info > .clickable-tag')
      const previous = await tags.last().boundingBox()
      expect(box.height).toBeGreaterThanOrEqual(Math.floor(36 * zoom))
      expect((await checkbox.boundingBox()).width).toBeGreaterThanOrEqual(Math.floor(18 * zoom))
      expect(box.x + box.width).toBeLessThanOrEqual(width)
      if (box.y < previous.y + previous.height) {
        expect(box.x - previous.x - previous.width).toBeGreaterThanOrEqual(Math.floor(24 * zoom))
      }
    }
    // The padded edge should toggle the checkbox without touching the adjacent tag.
    await control.click({position: {x: 5, y: 18}})
    await expect(checkbox).toBeChecked()
    await expect(bar.getByText('全部草稿 ' + (hasExistingChanges ? 2 : 0))).toBeVisible()
    await expect(grid.getByText('OnlyNew', {exact: true})).toHaveCount(0)
    await expect(grid.getByText('Unchanged', {exact: true})).toHaveCount(0)
    if (hasExistingChanges) {
      await expect(bar.getByText('新增 1')).toBeVisible()
      await expect(bar.getByText('修改 1')).toBeVisible()
      await expect(grid.getByText('Shared', {exact: true}).first()).toBeVisible()
      await expect(grid.getByText('ExistingCreate', {exact: true}).first()).toBeVisible()
      await bar.getByText('查看列表').click()
      await expect(bar.locator('.draft-item-row')).toHaveCount(2)
    }
    await bar.getByText('显示全部').click()
    await expect(checkbox).not.toBeChecked()
    await expect(grid.getByText('OnlyNew', {exact: true}).first()).toBeVisible()
  })
}

test('series and categories wait for dismissal, then show progress until rows return', async ({page}) => {
  const requests = []
  let hold
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url())
    const data = {
      '/api/series': {items: [{id:1,name:'Series A'}, {id:2,name:'Series B'}]},
      '/api/models': {items: [{id:11,name:'Example'}]},
      '/api/models/subseries': {groups: [], combinations: []},
      '/api/config/rows': {items: [], total: 0},
      '/api/drafts/batch/current/1': {exists: true, batch: {id:'fixture'}, drafts: []}
    }
    if (url.pathname === '/api/config/rows' || url.pathname === '/api/models') {
      requests.push(url)
      if (hold) await hold
    }
    await route.fulfill({json: data[url.pathname] || {}})
  })
  await page.goto('/config')
  const outside = () => page.locator('.toolbar-card').click({position:{x:5,y:5}})
  const pickers = page.locator('.select-all-wrapper')
  const series = page.locator('.el-popper.series-picker')
  const category = page.locator('.el-popper.category-picker')
  const checkClose = async (popup, text) => {
    let release
    hold = new Promise(resolve => {release = resolve})
    expect(requests).toHaveLength(0)
    await outside()
    await expect(popup).toBeHidden()
    await expect(page.getByText(text)).toBeVisible()
    release()
    hold = null
    await expect(page.getByText(text)).toBeHidden()
  }
  await pickers.nth(0).locator('.el-select__wrapper').click()
  await series.getByRole('button',{name:'全选',exact:true}).click()
  await series.getByRole('button',{name:'清空',exact:true}).click()
  await series.getByText('Series A').click()
  await checkClose(series,'正在更新产品系列…')
  expect(requests.map(url => url.pathname)).toEqual(['/api/models','/api/config/rows'])
  requests.length = 0
  await pickers.nth(2).locator('.el-select__wrapper').click()
  await category.getByText('Probes',{exact:true}).click()
  await category.getByText('Biopsy guide',{exact:true}).click()
  await checkClose(category,'正在更新配置分类…')
  expect(requests).toHaveLength(1)
  expect(requests[0].searchParams.get('categories')).not.toMatch(/Probes|Biopsy guide/)
  requests.length = 0
  await pickers.nth(2).locator('.el-select__wrapper').click()
  await category.getByText('Probes',{exact:true}).click()
  await category.getByText('Probes',{exact:true}).click()
  await outside()
  await expect(category).toBeHidden()
  await expect(page.locator('.toolbar')).not.toHaveAttribute('inert','')
  expect(requests).toHaveLength(0)
})
