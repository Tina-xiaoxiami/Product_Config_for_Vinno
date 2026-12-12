import { test, expect } from '@playwright/test'

test('registration groups views by market and opens review without switching markets', async ({ page }) => {
  await page.goto('/registration-manage')
  const marketTabs = page.getByRole('tablist')
  const domestic = marketTabs.getByRole('tab', { name: '国内注册' })
  const overseas = marketTabs.getByRole('tab', { name: '海外注册' })
  const summary = page.getByTestId('registration-difference-summary')
  const detail = page.getByPlaceholder('搜索注册型号', { exact: true })
  const addPackage = page.getByRole('button', { name: '新增注册资料包', exact: true })
  const review = page.getByRole('button', { name: '待审核', exact: true })

  await expect(marketTabs.getByRole('tab')).toHaveCount(2)
  await expect(domestic).toHaveAttribute('aria-selected', 'true')
  await expect(summary).toBeVisible()
  await page.getByText('逐型号明细', { exact: true }).click()
  await expect(detail).toBeVisible()
  await expect(summary).toBeHidden()
  await expect(addPackage).toBeVisible()
  await page.getByRole('button', { name: /查看注册资料版本/ }).click()
  const history = page.getByRole('dialog', { name: '注册资料版本' })
  await expect(history).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(history).toBeHidden()

  await overseas.click()
  await expect(overseas).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByTestId('overseas-registration-query')).toBeVisible()
  await expect(page.getByLabel('海外注册国家')).toBeVisible()
  await expect(addPackage).toBeHidden()
  await review.click()
  const reviewDrawer = page.getByRole('dialog', { name: '数据审核与修正' })
  await expect(reviewDrawer.getByTestId('data-review-center')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(reviewDrawer).toBeHidden()
  await expect(overseas).toHaveAttribute('aria-selected', 'true')

  await domestic.click()
  await expect(detail).toBeVisible()
  await page.getByText('差异汇总', { exact: true }).click()
  await expect(summary).toBeVisible()

  await page.setViewportSize({ width: 332, height: 720 })
  await overseas.click()
  await expect(overseas).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByRole('combobox', { name: '海外注册国家' })).toBeVisible()
  await review.click()
  await expect(reviewDrawer).toBeVisible()
})

test('domestic registration keeps compact search and probe headers visible while scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 760 })
  const models = Array.from({ length: 55 }, (_, index) => ({
    model_key: `model-${index + 1}`,
    model_name: `注册测试型号 ${index + 1}`,
    scopes: [{ registration_model_id: index + 1, package_id: 1, version_id: 1, version_no: 1,
      status: 'active', is_enabled: true, registration_number: '测试证 1' }]
  }))
  models[54].scopes.push({ registration_model_id: 56, package_id: 2, version_id: 2, version_no: 1,
    status: 'active', is_enabled: false, registration_number: '测试证 2' })
  const probes = Array.from({ length: 55 }, (_, index) => ({
    probe_model: `注册测试探头 ${index + 1}`,
    registration_status: 'registered'
  }))
  await page.route(/\/api\/registrations\/model-catalog\?/, route => {
    const query = new URL(route.request().url()).searchParams.get('q') || ''
    return route.fulfill({ json: { items: models.filter(model => model.model_name.includes(query)) } })
  })
  await page.route(/\/api\/registrations\/models\/\d+\/probes(?:\?|$)/, route =>
    route.fulfill({ json: { items: route.request().url().includes('/56/probes') ? probes.slice(0, -1) : probes } }))
  await page.goto('/registration-manage')
  await page.getByText('逐型号明细', { exact: true }).click()

  const search = page.getByRole('textbox', { name: '搜索注册型号' })
  const actions = page.getByRole('button', { name: '新增注册资料包', exact: true })
  const panel = page.getByRole('region', { name: '逐型号明细' })
  const modelList = panel.locator('.model-list')
  const probeTableBody = panel.locator('.probe-table .el-scrollbar__wrap')
  const header = panel.getByRole('columnheader', { name: '注册探头型号', exact: true })
  await expect(panel.getByText('注册测试探头 55', { exact: true })).toBeAttached()
  const searchTop = (await search.boundingBox()).y
  const headerTop = (await header.boundingBox()).y
  expect(searchTop).toBeCloseTo((await actions.boundingBox()).y, -1)

  await modelList.evaluate(element => { element.scrollTop = 180 })
  await probeTableBody.evaluate(element => { element.scrollTop = 180 })
  await expect.poll(() => modelList.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
  await expect.poll(() => probeTableBody.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
  expect((await search.boundingBox()).y).toBe(searchTop)
  expect((await header.boundingBox()).y).toBe(headerTop)

  await search.fill('注册测试型号 55')
  await search.press('Enter')
  await expect(panel.getByRole('heading', { name: '注册测试型号 55', exact: true })).toBeVisible()
  await expect.poll(() => probeTableBody.evaluate(element => element.scrollTop)).toBe(0)
  await expect(modelList.getByRole('button', { name: /注册测试型号 55/ })).toHaveCount(1)

  await panel.getByRole('button', { name: '对比变更' }).click()
  const comparison = page.getByRole('dialog', { name: /注册测试型号 55.*注册变更对比/ })
  await expect(comparison.getByText('跨证范围对比 · 承接关系待确认')).toBeVisible()
  await expect(comparison.getByText('新增所列探头 1')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(comparison).toBeHidden()

  await page.setViewportSize({ width: 702, height: 720 })
  const workspace = page.locator('.workspace-content')
  await expect.poll(() => workspace.evaluate(element => element.scrollWidth - element.clientWidth)).toBe(0)
  await workspace.evaluate(element => { element.scrollTop = 180 })
  await expect.poll(() => workspace.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
  await expect(search).toBeInViewport()
})

test('master data navigation groups measurement and keeps edited imports on their page', async ({ page }) => {
  page.setDefaultTimeout(10000)
  await page.goto('/models')
  const group = page.getByRole('menuitem', { name: /^基础数据管理/ })
  const measurementLink = group.getByRole('menuitem', { name: '测量库', exact: true })
  await expect(group.getByRole('menuitem', { name: '产品型号', exact: true })).toHaveAttribute('aria-current', 'page')
  await measurementLink.click()
  await expect(page).toHaveURL(/\/measurements$/)
  await expect(page.locator('.measurement-library')).toBeVisible()
  await expect(measurementLink).toBeVisible()
  await expect(measurementLink).toHaveAttribute('aria-current', 'page')
  await page.getByRole('button', { name: '导入人用中文表', exact: true }).click()
  await expect(page.getByRole('dialog', { name: '导入人用测量库' })).toHaveCSS('--el-color-primary', '#2563c9')
  const versionField = page.getByRole('dialog', { name: '导入人用测量库' }).getByLabel('来源版本')
  expect((await versionField.locator('..').boundingBox()).height).toBe(36)
  await page.getByRole('dialog', { name: '导入人用测量库' }).getByLabel('来源版本').fill('尚未导入')
  const goingBack = page.goBack()
  const warning = page.getByRole('dialog', { name: '尚未导入', exact: true })
  await warning.getByRole('button', { name: '继续导入', exact: true }).click()
  await goingBack
  await expect(page).toHaveURL(/\/measurements$/)
  await expect(measurementLink).toHaveAttribute('aria-current', 'page')
  await page.getByRole('dialog', { name: '导入人用测量库' }).getByRole('button', { name: '取消', exact: true }).click()
  await warning.getByRole('button', { name: '放弃', exact: true }).click()
  await group.getByRole('menuitem', { name: '产品型号', exact: true }).click()
  await expect(page.locator('.model-table-area')).toBeVisible()
})

test('workspace frames share typography and surfaces across modules without page overflow', async ({ page }, testInfo) => {
  test.setTimeout(120000)
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.setViewportSize({ width: 1440, height: 960 })
  const pages = [
    ['models', '产品型号'], ['template-features', '模板管理'], ['probe-models', '探头&应用'],
    ['applications', '探头&应用'], ['feature-manage', '模板管理'], ['registration-manage', '注册管理'],
    ['measurements', '测量库'], ['config', '配置管理'], ['compare', '配置对比'],
    ['version-compare', '版本对比'], ['versions', '版本历史'],
    ['probe-config', '探头配置管理'], ['probe-versions', '版本历史'], ['knowledge', '产品知识库']
  ]
  for (const [path, title] of pages) {
    await page.goto(`/${path}`)
    await expect(page.locator('.workspace-page-header')).toHaveCount(0)
    await expect(page.locator('.el-aside .el-menu-item[aria-current="page"]')).toBeVisible()
    await expect(page.locator('.system-workspace > .el-container > .el-main')).toHaveCSS('background-color', 'rgb(238, 243, 249)')
    await expect(page.locator('.workspace-content')).toBeVisible()
    await expect(page.locator('.workspace-module-navigation')).toHaveCount(0)
    await page.waitForLoadState('networkidle')
    const controlSizes = await page.locator('.workspace-content').evaluate(root => {
      const visible = element => element.getClientRects().length && element.getBoundingClientRect().height > 0
      const selectors = [
        '.el-input--small > .el-input__wrapper', '.el-select--small .el-select__wrapper',
        '.el-button--small:not(.is-text):not(.is-link):not(.is-circle)'
      ]
      return selectors.flatMap(selector => [...root.querySelectorAll(selector)].filter(visible).map(element => ({
        selector, height: element.getBoundingClientRect().height
      })))
    })
    for (const control of controlSizes) expect(control.height, `${path}: ${control.selector}`).toBeGreaterThanOrEqual(32)
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)
    expect(overflow, path).toBe(false)
    if (path === 'models') {
      const table = await page.locator('.model-table-area').boundingBox()
      const content = await page.locator('.workspace-content').boundingBox()
      expect(table.height).toBeGreaterThan(200)
      expect(table.y + table.height).toBeLessThanOrEqual(content.y + content.height + 1)
    }
    await page.screenshot({ path: testInfo.outputPath(`${path}.png`), fullPage: false })
  }
  await page.setViewportSize({ width: 860, height: 720 })
  await page.goto('/models')
  await expect(page.locator('.model-table-area')).toBeVisible()
  await expect(page.locator('.system-workspace > .el-container > .el-main')).toHaveCSS('padding', '8px')
  await page.getByRole('button', { name: '收起导航', exact: true }).click()
  await expect(page.getByRole('button', { name: '展开导航', exact: true })).toBeVisible()
  await expect(page.locator('.el-aside')).toHaveCSS('width', '64px')
  await page.waitForLoadState('networkidle')
  const pagination = await page.locator('.pagination-wrapper').boundingBox()
  const content = await page.locator('.workspace-content').boundingBox()
  expect(pagination.y + pagination.height).toBeLessThanOrEqual(content.y + content.height + 1)
  await page.screenshot({ path: testInfo.outputPath('compact-models.png'), fullPage: false })
  expect(errors).toEqual([])
})
