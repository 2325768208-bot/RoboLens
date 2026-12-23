import { expect, test } from '@playwright/test'
import { cpSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const work = process.env.ROBOLENS_TEST_WORK ?? '../work'

test('preview dated runs, preserve batch on reanalysis, locate source', async ({ page }) => {
  const root = mkdtempSync(join(tmpdir(), 'robolens-batch-'))
  try {
    for (const name of ['20260102-a', '20260102-b', '20260101-c'])
      cpSync(join(work, 'phase2-demo'), join(root, name, 'dataset', 'robot'), { recursive: true })
    await page.goto('/')
    await page.getByRole('button', { name: '打开数据集' }).click()
    await page.getByLabel('本地目录').fill(root)
    await page.getByText('打开并分析').click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('已选 2 个数据集 · 6 条示教')
    await page.setViewportSize({ width: 390, height: 844 })
    expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true)
    await dialog.getByLabel('目录日期').selectOption('-1')
    await expect(dialog).toContainText('已选 3 个数据集 · 9 条示教')
    await dialog.getByLabel('全选当前分组').uncheck()
    await expect(dialog.getByText('开始分析')).toBeDisabled()
    await dialog.getByLabel('目录日期').selectOption('0')
    await dialog.getByText('开始分析').click()
    await expect(page.locator('.stat').first()).toContainText('6条')
    await page.setViewportSize({ width: 1440, height: 960 })
    await page.locator('nav').getByText('检测设置').click()
    await page.getByLabel('中段低变化最短时长（秒）', { exact: true }).fill('5')
    await page.getByText('应用并重新分析').click()
    await expect(page.locator('.stat').first()).toContainText('6条')
    await page.locator('nav').getByText('示教列表').click()
    await page.getByLabel('搜索').fill('20260102-b')
    await expect(page.locator('tbody tr')).toHaveCount(3)
    await page.locator('tbody tr').first().click()
    await expect(page.locator('.runOrigin')).toContainText('20260102-b/dataset/robot · EP 000')
    await expect(page.locator('canvas')).toBeVisible()
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test('show zero duration flags and adjust the threshold across runs', async ({ page }) => {
  const root = mkdtempSync(join(tmpdir(), 'robolens-duration-'))
  try {
    for (const name of ['a', 'b', 'c']) cpSync(join(work, 'good'), join(root, name), { recursive: true })
    await page.goto('/')
    await page.getByRole('button', { name: '打开数据集' }).click()
    await page.getByLabel('本地目录').fill(root)
    await page.getByText('打开并分析').click()
    await page.getByText('开始分析').click()
    const band = page.locator('.outliers')
    await expect(band).toContainText('过长 0 条')
    await expect(band).toContainText('过短 0 条')
    await page.locator('.bars button').first().hover()
    await expect(page.locator('.chartTip')).toContainText('偏差 -11.1%')
    await page.getByText('按偏差查看').click()
    await expect(page.getByLabel('排序')).toHaveValue('deviation')
    await expect(page.locator('tbody tr')).toHaveCount(9)
    await page.getByLabel('时长偏差阈值').selectOption('10')
    await expect(page.getByRole('button', { name: '过长 3' })).toBeVisible()
    await page.getByRole('button', { name: '过短 3' }).click()
    await expect(page.locator('tbody tr')).toHaveCount(3)
    await page.locator('nav').getByText('数据概览').click()
    await expect(page.locator('.bar.long')).toHaveCount(3)
    await expect(page.locator('.bar.short')).toHaveCount(3)
    await page.getByLabel('时长偏差阈值').selectOption('30')
    await expect(band).toContainText('过长 0 条')
    await page.reload()
    await page.getByRole('button', { name: '打开数据集' }).click()
    await page.getByLabel('本地目录').fill(root)
    await page.getByText('打开并分析').click()
    await page.getByText('开始分析').click()
    await expect(page.getByLabel('时长偏差阈值')).toHaveValue('30')
    await page.setViewportSize({ width: 390, height: 844 })
    expect(await page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})
