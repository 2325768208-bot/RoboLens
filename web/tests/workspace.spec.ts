import { test, expect, type Page } from '@playwright/test'
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const snapshots = JSON.parse(readFileSync('../docs/public_samples.json', 'utf8'))
const publicRoot = process.env.ROBOLENS_TEST_PUBLIC ?? '../work/public'
const files = new Map(
  Object.keys(snapshots).map((repo) => [repo.split('/')[1], Object.keys(snapshots[repo].sha256)]),
)

function publicDataset(name: string) {
  test.skip(!publicRoot, 'Requires optional public snapshot: ' + name)
  const path = resolve(publicRoot, name)
  const missing = files.get(name)!.find((file) => !existsSync(resolve(path, file)))
  test.skip(!!missing, 'Missing public snapshot file: ' + name + '/' + missing)
  return path
}

async function open(page: Page, path: string) {
  await page.getByRole('button', { name: '打开数据集' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: '浏览' })).toBeEnabled()
  await dialog.getByLabel('本地目录').fill(path)
  await expect(dialog.getByLabel('本地目录')).toHaveValue(path)
  const result = page.waitForResponse((res) => res.url().endsWith('/api/open'))
  await dialog.getByText('打开并分析').click()
  const response = await result
  if (!response.ok() && !path.includes('does-not-exist')) throw Error(await response.text())
  await expect(page.getByRole('status')).toHaveCount(0)
}
const nav = (page: Page, name: string) => page.locator('nav').getByText(name).click()
test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await expect(page.locator('h1')).toBeVisible()
})

test('directory browser, invalid path, old workspace kept, JSON download', async ({ page }) => {
  await page.getByRole('button', { name: '打开数据集' }).click()
  const d = page.getByRole('dialog')
  await expect(d.getByRole('button', { name: '浏览', exact: true })).toBeEnabled()
  await d.getByLabel('本地目录').fill('work')
  await d.getByRole('button', { name: '浏览', exact: true }).click()
  await d.locator('.folders button').filter({ hasText: 'phase2-demo' }).click()
  await expect(d.locator('.current')).toBeVisible()
  await d.getByText('打开并分析').click()
  await expect(page.locator('h1')).toHaveText('phase2-demo')
  await open(page, 'work/does-not-exist')
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page.locator('h1')).toHaveText('phase2-demo')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出报告' }).click()
  const file = await download
  expect(file.suggestedFilename()).toBe('phase2-demo-robolens.json')
  const report = JSON.parse(readFileSync(await file.path(), 'utf8'))
  expect(report.summary.total_errors).toBe(2)
  expect(report.summary.review_events).toBe(4)
})

test('jump to injected spike, switch signal, inspect frames and apply thresholds', async ({ page }) => {
  await open(page, 'work/phase2-demo')
  await nav(page, '异常中心')
  await page.getByLabel('类型', { exact: true }).selectOption('MOVE001')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await page.getByText('定位', { exact: true }).click()
  await expect(page.getByLabel('当前帧')).toHaveValue('27')
  await expect(page.locator('.notice')).toContainText('27–29')
  await expect(page.locator('.channels .focus')).toContainText('joint_1')
  await page.getByLabel('下一帧').click()
  await expect(page.getByLabel('当前帧')).toHaveValue('28')
  await page.getByText('观测状态', { exact: true }).click()
  await expect(page.getByLabel('观测状态曲线')).toBeVisible()
  await page.getByLabel('放大', { exact: true }).click()
  await expect(page.locator('.zoom')).toContainText('2×')
  await page.locator('.channels button').first().click()
  await expect(page.locator('.channels .off')).toHaveCount(1)
  await page.getByLabel('重置视图').click()
  await expect(page.locator('.channels .off')).toHaveCount(0)
  await nav(page, '检测设置')
  await page.getByLabel('中段低变化最短时长（秒）', { exact: true }).fill('5')
  await page.getByText('应用并重新分析').click()
  await expect(page.locator('.stat').last().locator('strong')).toHaveText('3项')
})

test('damaged frames and missing dataset do not leave a false trajectory', async ({ page }) => {
  await open(page, 'work/broken')
  await expect(page.locator('.notice').first()).toContainText('结构错误')
  await nav(page, '轨迹分析')
  await expect(page.getByRole('alert')).toContainText('曲线')
  await expect(page.locator('canvas')).toHaveCount(0)
  await page.getByLabel('下一条').click()
  await expect(page.locator('canvas')).toBeVisible()
})

test('public snapshots, 2 to 14 channels, pagination and narrow display', async ({ page }) => {
  test.setTimeout(90000)
  const errs: string[] = []
  page.on('pageerror', (e) => errs.push(e.message))
  for (const repo of Object.keys(snapshots)) {
    const name = repo.split('/')[1]
    await open(page, publicDataset(name))
    await expect(page.locator('h1')).toHaveText(name)
    await nav(page, '数据集详情')
    await expect(page.locator('.spec').first()).toContainText(snapshots[repo].action[0] + ' 维')
    await nav(page, '示教列表')
    if (snapshots[repo].episodes > 12) await page.getByLabel('下一页').click()
    await page.getByLabel('搜索').fill('EP 001')
    await expect(page.locator('tbody tr')).toHaveCount(1)
    await page.getByRole('button', { name: '编辑', exact: true }).click()
    await expect(page.locator('.channels button')).toHaveCount(snapshots[repo].action[0])
    await page.getByText('观测状态', { exact: true }).click()
    await expect(page.locator('.channels button')).toHaveCount(snapshots[repo].state[0])
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByLabel('打开导航').click()
  await nav(page, '数据概览')
  await expect(page.locator('.plot')).toBeVisible()
  expect(await page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
  expect(errs).toEqual([])
})

test('synchronized playback, seek to camera issue, persist and export review', async ({ page }) => {
  await open(page, 'work/video-demo')
  await expect(page.getByText(/匹配 243 帧/)).toBeVisible()
  await nav(page, '异常中心')
  await page.getByLabel('类型', { exact: true }).selectOption('VID006')
  await page.getByText('定位', { exact: true }).click()
  await expect(page.locator('.notice')).toContainText('疑似画面冻结')
  const slider = page.getByLabel('当前帧')
  await expect(page.locator('.notice')).toContainText('wrist 同期 6/6')
  await expect(page.locator('.reviewCamera')).toContainText('top')
  const freeze = Number(await slider.inputValue())
  expect(freeze).toBeGreaterThanOrEqual(24)
  await expect(page.locator('.cameraGrid img')).toHaveCount(2)
  await page.getByLabel('播放速度').selectOption('2')
  await page.getByText('循环复核 · 25–41').click()
  await expect.poll(async () => Number(await slider.inputValue())).toBeGreaterThan(33)
  await expect.poll(async () => Number(await slider.inputValue())).toBeLessThan(32)
  await page.getByLabel('首帧').click()
  await expect(page.getByText('循环复核 · 25–41')).toHaveAttribute('aria-pressed', 'false')
  await expect(page.locator('.cameraGrid img').first()).toHaveAttribute('alt', /第 0 帧/)
  await page.getByLabel('播放速度').selectOption('0.5')
  await page.getByLabel('播放', { exact: true }).click()
  await expect.poll(async () => Number(await slider.inputValue())).toBeGreaterThan(0)
  await page.getByLabel('暂停').click()
  await page.getByLabel('末帧').click()
  await expect(slider).toHaveValue('59')
  await expect(page.locator('.cameraGrid img').last()).toHaveAttribute('alt', /第 59 帧/)
  await page.getByLabel('复核范围').selectOption('segment')
  await expect(page.getByLabel('起始帧', { exact: true })).toHaveValue(String(freeze))
  await page.getByLabel('复核决定').selectOption('exclude')
  await page.getByLabel('复核备注').fill('画面复核 demo')
  await page.getByText('保存复核').click()
  await expect(page.getByText('已保存')).toBeVisible()
  await open(page, 'work/video-demo')
  await nav(page, '轨迹分析')
  await page.getByLabel('下一条').click()
  await page.getByText(/画面复核 demo/).click()
  await expect(page.getByLabel('复核决定')).toHaveValue('exclude')
  await expect(slider).toHaveValue(String(freeze))
  for (const format of ['html', 'selection', 'csv', 'md']) {
    await page.getByLabel('导出格式').click()
    await expect(page.locator('.downloadHint')).toHaveCount(0)
    await page
      .locator('.formatMenu button')
      .nth(['json', 'html', 'md', 'csv', 'selection'].indexOf(format))
      .click()
    const download = page.waitForEvent('download')
    await page.getByRole('button', { name: '导出报告' }).click()
    const file = await download
    expect(readFileSync(await file.path(), 'utf8')).toContain(
      format === 'md' ? 'wrist 同期 6/6' : format === 'csv' ? 'MOVE001' : '画面复核 demo',
    )
  }
  await page.getByText('撤销标记').click()
  await expect(page.getByText(/画面复核 demo/)).toHaveCount(0)
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
})
test('public AV1, H264 and depth playback at last frame', async ({ page }) => {
  for (const [name, count] of [
    ['svla_so101_pickplace', 2],
    ['so101-spinning-table-failures', 3],
  ] as const) {
    await open(page, publicDataset(name))
    await nav(page, '轨迹分析')
    await page.getByLabel('下一条').click()
    await page.getByLabel('末帧').click()
    await expect(page.locator('.cameraGrid img')).toHaveCount(count)
    await expect
      .poll(() =>
        page
          .locator('.cameraGrid img')
          .evaluateAll((nodes) => nodes.filter((n) => (n as HTMLImageElement).naturalWidth > 0).length),
      )
      .toBe(count)
  }
})

test('small public sample shows four wrist freezes immediately on import', async ({ page }) => {
  await open(page, publicDataset('so101-spinning-table-failures'))
  await expect(page.locator('.videoScan')).toContainText('匹配 3,036 帧')
  await expect(page.locator('.stat').last().locator('strong')).toHaveText('4项')
  await expect(page.locator('.distribution')).not.toContainText('100%')
  await expect(page.locator('tbody tr')).toHaveCount(4)
  await expect(page.locator('tbody tr').first()).toContainText('疑似画面冻结')
  await expect(page.locator('tbody tr').first()).toContainText('head 同期 12/29')
  await page.setViewportSize({ width: 390, height: 844 })
  expect(
    await page
      .locator('.issueTable')
      .evaluate(
        (t) => t.getBoundingClientRect().right <= innerWidth && t.scrollWidth <= t.clientWidth + 1,
      ),
  ).toBe(true)
  await page.setViewportSize({ width: 1440, height: 960 })
  await page.getByRole('button', { name: '重新检查视频' }).click()
  await expect(page.getByRole('status')).toHaveCount(0)
  await expect(page.locator('tbody tr')).toHaveCount(4)
})

test('large import shows real progress, usable pages and automatic final results', async ({ page }) => {
  test.setTimeout(90000)
  await open(page, publicDataset('svla_so101_pickplace'))
  const progress = page.getByRole('progressbar', { name: '视频检查进度' })
  await expect(progress).toBeVisible()
  await expect(page.locator('.coverageState')).toHaveText('检查中')
  await expect(page.getByRole('button', { name: '导出报告' })).toBeDisabled()
  await expect
    .poll(async () => Number(await progress.getAttribute('value')), { timeout: 15000 })
    .toBeGreaterThan(0)
  await nav(page, '轨迹分析')
  await expect(page.locator('canvas')).toBeVisible()
  await expect(page.locator('.cameraGrid img')).toHaveCount(2)
  await nav(page, '数据概览')
  await expect(page.locator('.videoScan')).toContainText('匹配 23,878 帧', { timeout: 65000 })
  await expect(progress).toHaveCount(0)
  await expect(page.getByRole('button', { name: '导出报告' })).toBeEnabled()
  await expect(page.locator('.coverageState')).not.toContainText('检查中')
})

test('incomplete scan and a dataset switch never advertise a clean result', async ({ page }) => {
  await open(page, publicDataset('xarm_lift_medium'))
  await expect(page.locator('.coverageState')).toHaveText('检查中')
  await open(page, 'work/broken')
  await expect(page.locator('.coverageState')).toHaveText('检查未完成')
  await expect(page.getByRole('button', { name: '重试视频检查' })).toBeVisible()
  await open(page, 'work/phase2-demo')
  await expect(page.locator('.videoScan')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'phase2-demo' })).toBeVisible()
})

test('review queue keeps a draft during range editing and retains findings after a decision', async ({
  page,
}) => {
  await open(page, 'work/video-demo')
  await page.getByRole('button', { name: '开始复核' }).click()
  await expect(page.locator('.notice')).toContainText('TIME001')
  await expect(page.getByLabel('复核范围')).toHaveValue('segment')
  await page.getByLabel('复核备注').fill('核对时间间隔')
  await page.getByLabel('复核决定').selectOption('keep')
  await page.getByLabel('起始帧', { exact: true }).fill('8')
  await expect(page.getByLabel('复核备注')).toHaveValue('核对时间间隔')
  await expect(page.getByLabel('复核决定')).toHaveValue('keep')
  await page.getByRole('button', { name: '保存复核' }).click()
  await expect(page.getByText('已保存')).toBeVisible()
  await page.getByRole('button', { name: /下一项未复核/ }).click()
  await expect(page.locator('.notice')).toContainText('TIME002')
  await nav(page, '异常中心')
  await page.getByLabel('类型', { exact: true }).selectOption('TIME001')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await expect(page.locator('.manual')).toContainText('保留')
  await page.getByLabel('仅看未复核').check()
  await expect(page.locator('tbody tr')).toHaveCount(0)
  await page.getByLabel('仅看未复核').uncheck()
  await page.getByText('定位', { exact: true }).click()
  await page.getByText(/核对时间间隔/).click()
  await page.getByRole('button', { name: '撤销标记' }).click()
  await expect(page.getByText(/核对时间间隔/)).toHaveCount(0)
})

test('play from zero when the first animation timestamp predates the click', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await open(page, 'work/video-demo')
  await nav(page, '轨迹分析')
  await expect(page.locator('.cameraGrid img')).toHaveCount(2)
  const slider = page.getByLabel('当前帧')
  await expect(slider).toHaveValue('0')
  await page.getByLabel('播放', { exact: true }).evaluate((button) => {
    // The browser can timestamp the next callback at the start of the current paint cycle.
    const first = performance.now() - 3
    const raf = window.requestAnimationFrame.bind(window)
    window.requestAnimationFrame = (cb) => {
      window.requestAnimationFrame = raf
      return raf(() => cb(first))
    }
    ;(button as HTMLButtonElement).click()
  })
  await expect
    .poll(async () => errors.length || Number(await slider.inputValue({ timeout: 1000 })))
    .toBeGreaterThan(0)
  expect(errors).toEqual([])
  await page.getByLabel('暂停', { exact: true }).click()
  await expect(page.locator('.cameraGrid img')).toHaveCount(2)
  await expect(page.getByLabel('动作指令曲线')).toBeVisible()
})

test('filter duration outliers, stage a deletion and undo', async ({ page }) => {
  await open(page, publicDataset('pusht'))
  await page.getByRole('button', { name: '查看并清理' }).click()
  await expect(page.getByRole('button', { name: '偏差过大 104' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await page.getByRole('button', { name: /^过长 / }).click()
  await expect(page.locator('tbody tr').first()).toContainText('过长')
  await page.getByRole('button', { name: /^过短 / }).click()
  const row = page.locator('tbody tr').first()
  await expect(row).toContainText('过短')
  await row.getByRole('button', { name: '删除' }).click()
  await expect(page.locator('.editBar')).toContainText('删除 1 条')
  await row.getByRole('button', { name: '撤销删除' }).click()
  await expect(page.locator('.editBar')).toHaveCount(0)
})

test('export a trimmed playable copy, with one episode removed', async ({ page }, testInfo) => {
  await open(page, 'work/video-demo')
  await nav(page, '示教列表')
  await page.locator('tbody tr').first().getByRole('button', { name: '删除' }).click()
  await page.locator('tbody tr').nth(1).getByRole('button', { name: '编辑', exact: true }).click()
  await page.getByRole('button', { name: '裁剪', exact: true }).click()
  await page.getByLabel('保留起始帧').fill('14')
  await page.getByLabel('保留结束帧').fill('45')
  await page.getByText('查看起点', { exact: true }).click()
  await expect(page.getByLabel('当前帧')).toHaveValue('14')
  await page.getByText('加入裁剪', { exact: true }).click()
  await expect(page.locator('.editBar')).toContainText('保留 2 条 · 34 帧')
  await page.getByRole('button', { name: '导出清理副本' }).click()
  await page.getByLabel('副本目录').fill(testInfo.outputPath('cleaned-demo'))
  await page.getByRole('button', { name: '确认生成副本' }).click()
  await expect(page.getByText('副本已校验并保存')).toBeVisible()
  await page.getByRole('button', { name: '打开副本' }).click()
  await expect(page.locator('h1')).toHaveText('cleaned-demo')
  await expect(page.locator('.videoScan')).toContainText('匹配 68 帧')
  await nav(page, '轨迹分析')
  await expect(page.locator('.cameraGrid img')).toHaveCount(2)
  await page.getByLabel('末帧').click()
  await expect(page.getByLabel('当前帧')).toHaveValue('31')
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
})

test('compact sidebar, keyboard navigation, status filters and mobile drawer', async ({ page }) => {
  await open(page, 'work/phase2-demo')
  const toggle = page.getByRole('button', { name: '收起侧栏' })
  const margin = () => page.locator('main').evaluate((el) => el.getBoundingClientRect().left)
  const initial = await margin()
  await toggle.click()
  expect(await margin()).toBeLessThan(initial)
  const current = page.getByRole('navigation').getByRole('button', { name: '数据概览' })
  await expect(current).toHaveAttribute('aria-current', 'page')
  await expect(current).toHaveAttribute('title', '数据概览')
  await page
    .locator('.legend')
    .getByRole('button', { name: /确认错误/ })
    .press('Enter')
  await expect(page.getByLabel('状态', { exact: true })).toHaveValue('error')
  await current.press('Enter')
  await page
    .locator('.plot')
    .getByRole('button', { name: /EP 001/ })
    .press('Enter')
  await expect(page.locator('canvas')).toBeVisible()
  await page.getByRole('button', { name: '展开侧栏' }).click()
  expect(await margin()).toBe(initial)
  await page.setViewportSize({ width: 390, height: 844 })
  const menu = page.getByRole('button', { name: '打开导航' })
  await menu.click()
  await expect(page.getByRole('dialog', { name: '导航' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(menu).toBeFocused()
  await menu.click()
  await nav(page, '数据概览')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('.plot')).toBeVisible()
})

test('overview keeps long names, chart labels, evidence and actions in bounds', async ({ page }) => {
  await open(page, publicDataset('pusht'))
  for (const width of [1440, 1280, 1024, 981, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.locator('.bars button').last().focus()
    const tip = await page.locator('.chartTip').boundingBox()
    expect(tip!.x + tip!.width).toBeLessThanOrEqual(width)
    expect(
      await page
        .locator('.priority td.evidence')
        .first()
        .evaluate((el) => el.clientWidth > 120 && el.scrollWidth <= el.clientWidth + 1),
    ).toBe(true)
  }
  await page.getByLabel('示教分段').selectOption('180')
  await expect(page.locator('.bars button').first()).toHaveAccessibleName(/EP 180/)
  await page.locator('.bars button').first().press('Enter')
  await expect(page.locator('canvas')).toBeVisible()
})

test('numeric search, filter reset and return from episode editor', async ({ page }) => {
  await open(page, publicDataset('pusht'))
  await nav(page, '示教列表')
  await page.getByLabel('搜索').fill('ep174')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await page.getByRole('button', { name: '重置筛选' }).click()
  await page.getByRole('button', { name: /^过长 / }).click()
  await page.getByLabel('下一页').click()
  const row = page.locator('tbody tr').first()
  const name = await row.locator('td').first().innerText()
  await row.getByRole('button', { name: '编辑', exact: true }).click()
  await nav(page, '示教列表')
  await expect(row).toContainText(name)
  await expect(page.getByRole('button', { name: /^过长 / })).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('button', { name: '重置筛选' }).click()
  await expect(page.locator('tbody tr')).toHaveCount(12)
})

test('video, plot and channels share a viewport, expandable video and trim', async ({ page }) => {
  await open(page, publicDataset('so101-spinning-table-failures'))
  await page.getByText('定位', { exact: true }).first().click()
  const canvas = page.locator('canvas')
  await expect(canvas).toBeVisible()
  for (const [width, height] of [
    [1440, 960],
    [1280, 800],
    [1024, 768],
  ]) {
    await page.setViewportSize({ width, height })
    const rect = await canvas.boundingBox()
    expect(rect!.y + rect!.height).toBeLessThanOrEqual(height)
  }
  await expect(page.getByLabel('保留起始帧')).toBeHidden()
  await page.locator('.reviewCamera button').click()
  await expect(page.locator('.cameraGrid figure')).toHaveCount(1)
  await page.getByRole('button', { name: /还原画面/ }).click()
  await expect(page.locator('.cameraGrid figure')).toHaveCount(3)
  await page.getByRole('button', { name: '裁剪', exact: true }).click()
  await page.getByLabel('保留起始帧').fill('22')
  await page.getByText('查看起点', { exact: true }).click()
  await expect(page.getByLabel('当前帧')).toHaveValue('22')
  await page.getByText('收起裁剪').click()
  await page.getByRole('button', { name: '裁剪', exact: true }).click()
  await expect(page.getByLabel('保留起始帧')).toHaveValue('22')
})

test('settings groups, report choices, dialog focus and narrow widths', async ({ page }) => {
  await open(page, 'work/phase2-demo')
  await nav(page, '检测设置')
  await expect(page.locator('.prefGroup')).toHaveCount(4)
  await expect(page.locator('.fields input')).toHaveCount(15)
  const tail = page.getByLabel('末尾低变化最短时长（秒）')
  await tail.fill('4')
  await expect(page.getByText('1 项未应用')).toBeVisible()
  await page.getByRole('button', { name: '恢复默认值' }).click()
  await expect(tail).toHaveValue('2')
  const format = page.getByLabel('导出格式')
  await format.click()
  await page.keyboard.press('Escape')
  await expect(format).toBeFocused()
  await expect(page.locator('.formatMenu')).toHaveCount(0)
  await format.press('ArrowDown')
  await expect(page.locator('.formatMenu button').first()).toBeFocused()
  await page.keyboard.press('End')
  await page.keyboard.press('Enter')
  await expect(format).toContainText('筛选 CSV')
  await page.setViewportSize({ width: 320, height: 650 })
  await format.click()
  await page.getByRole('button', { name: /Markdown/ }).click()
  await expect(format).toContainText('Markdown')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出报告' }).click()
  expect((await download).suggestedFilename()).toMatch(/\.md$/)
  await page.getByRole('button', { name: '打开数据集' }).click()
  await expect(page.getByRole('button', { name: '浏览', exact: true })).toBeEnabled()
  await page.getByLabel('本地目录').fill('work/public')
  await expect(page.locator('.current')).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(page.locator('.openDialog')).toHaveCount(0)
})

test('metadata alignment and whole-dataset duration thresholds', async ({ page }) => {
  await open(page, publicDataset('pusht'))
  await expect(page.locator('aside img.markLogo')).toHaveJSProperty('complete', true)
  expect(
    await page.locator('aside img.markLogo').evaluate((el: HTMLImageElement) => el.naturalWidth),
  ).toBeGreaterThan(0)
  await expect(page.locator('.overview footer')).toHaveCount(0)
  for (const width of [1518, 960, 390]) {
    await page.setViewportSize({ width, height: 993 })
    const positions = await page.locator('.datasetMeta span').evaluateAll((nodes) =>
      nodes.map((node) => {
        const probe = document.createElement('i')
        probe.style.display = 'inline-block'
        node.appendChild(probe)
        const y = probe.getBoundingClientRect().top
        probe.remove()
        return y
      }),
    )
    expect(Math.max(...positions) - Math.min(...positions)).toBeLessThan(0.5)
  }
  await page.setViewportSize({ width: 1518, height: 993 })
  await page.getByLabel('示教分段').selectOption('180')
  const band = page.locator('.outliers')
  await expect(band).toContainText('全部 206 条 · 中位时长 12.2 秒')
  await expect(band).toContainText('短于 9.76 秒 48 条')
  await band.getByRole('button', { name: /超过 14.64 秒 56 条/ }).click()
  await expect(page.getByRole('button', { name: '过长 56' })).toHaveAttribute('aria-pressed', 'true')
})

test('independent start, middle and end thresholds and duration default', async ({ page }) => {
  await open(page, 'work/phase2-demo')
  await nav(page, '检测设置')
  const start = page.getByLabel('起始低变化最短时长（秒）')
  const middle = page.getByLabel('中段低变化最短时长（秒）')
  const end = page.getByLabel('末尾低变化最短时长（秒）')
  const deviation = page.getByLabel('同任务时长偏差（%）')
  await expect(start).toHaveValue('2')
  await expect(middle).toHaveValue('1')
  await expect(end).toHaveValue('2')
  await expect(deviation).toHaveValue('20')
  await start.fill('1.3')
  await middle.fill('4')
  await end.fill('1.2')
  await deviation.fill('17.5')
  await page.getByText('应用并重新分析').click()
  await expect(page.locator('.stat').first()).toContainText('3条')
  const result = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出报告' }).click()
  const report = JSON.parse(readFileSync(await (await result).path(), 'utf8'))
  expect(report.config).toMatchObject({
    head_idle_s: 1.3,
    idle_s: 4,
    tail_idle_s: 1.2,
    duration_pct: 17.5,
  })
  const holds = report.episodes[1].events.filter((e: { rule: string }) => e.rule === 'IDLE001')
  expect(holds.map((e: { evidence: { position: string } }) => e.evidence.position)).toEqual([
    'leading',
    'trailing',
  ])
  await nav(page, '检测设置')
  await page.getByRole('button', { name: '恢复默认值' }).click()
  await expect(start).toHaveValue('2')
  await expect(middle).toHaveValue('1')
  await expect(end).toHaveValue('2')
  await expect(deviation).toHaveValue('20')
  await page.setViewportSize({ width: 360, height: 800 })
  expect(await page.evaluate(() => document.body.scrollWidth <= innerWidth)).toBe(true)
})

test('autosave valid settings without applying, reopen, then reset persistently', async ({
  page,
  context,
}) => {
  await open(page, 'work/phase2-demo')
  await nav(page, '检测设置')
  const middle = page.getByLabel('中段低变化最短时长（秒）')
  await middle.fill('4.5')
  await page.getByLabel('起始低变化最短时长（秒）').fill('1.25')
  await page.getByLabel('同任务时长偏差（%）').fill('13.5')
  await page.getByLabel('检查夹爪通道的动作突变').check()
  await middle.fill('0')
  await expect(page.getByText('应用并重新分析')).toBeDisabled()
  await page.reload()
  await open(page, 'work/phase2-demo')
  await nav(page, '检测设置')
  await expect(middle).toHaveValue('4.5')
  await expect(page.getByLabel('检查夹爪通道的动作突变')).toBeChecked()
  await expect(page.getByLabel('同任务时长偏差（%）')).toHaveValue('13.5')
  await expect(page.locator('.fields .changed')).toHaveCount(0)
  await page.getByLabel('末尾低变化最短时长（秒）').fill('1.7')
  await nav(page, '数据概览')
  await nav(page, '检测设置')
  await expect(page.getByLabel('末尾低变化最短时长（秒）')).toHaveValue('1.7')
  await page.close()
  const reopened = await context.newPage()
  await reopened.goto('/')
  await open(reopened, 'work/phase2-demo')
  await nav(reopened, '检测设置')
  await expect(reopened.getByLabel('末尾低变化最短时长（秒）')).toHaveValue('1.7')
  await expect(reopened.getByLabel('起始低变化最短时长（秒）')).toHaveValue('1.25')
  await reopened.getByRole('button', { name: '恢复默认值' }).click()
  await reopened.reload()
  await open(reopened, 'work/phase2-demo')
  await nav(reopened, '检测设置')
  await expect(reopened.getByLabel('检查夹爪通道的动作突变')).not.toBeChecked()
  await expect(reopened.getByLabel('同任务时长偏差（%）')).toHaveValue('20')
  await expect(reopened.getByLabel('中段低变化最短时长（秒）')).toHaveValue('1')
  await expect(reopened.getByLabel('末尾低变化最短时长（秒）')).toHaveValue('2')
})

test('quick duration selection keeps other saved settings and applies on automatic startup', async ({
  page,
}) => {
  await open(page, 'work/phase2-demo')
  await nav(page, '检测设置')
  await page.getByLabel('中段低变化最短时长（秒）').fill('3.5')
  await nav(page, '数据概览')
  await open(page, publicDataset('pusht'))
  await page.getByLabel('时长偏差阈值').selectOption('15')
  await expect(page.getByLabel('时长偏差阈值')).toHaveValue('15')
  await nav(page, '示教列表')
  await page.getByLabel('时长偏差阈值').selectOption('25')
  await expect(page.getByLabel('时长偏差阈值')).toHaveValue('25')
  await page.route('**/api/start', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), initial: 'work/phase2-demo' } })
  })
  const ready = page.waitForResponse((res) => res.url().endsWith('/api/open'))
  await page.reload()
  expect((await (await ready).json()).report.config).toMatchObject({ idle_s: 3.5, duration_pct: 25 })
})

test('invalid saved fields do not prevent analysis or overwrite other fields', async ({ page }) => {
  await page.evaluate(() =>
    localStorage.setItem(
      'robolens.detection.v1',
      JSON.stringify({
        duration_pct: -1,
        head_idle_s: 3.75,
        min_steps: 3.5,
        include_gripper_spikes: 1,
        unknown: 'old',
      }),
    ),
  )
  await page.reload()
  await expect(page.getByRole('alert')).toContainText('部分检测参数无效')
  await open(page, 'work/phase2-demo')
  await nav(page, '检测设置')
  await expect(page.getByLabel('起始低变化最短时长（秒）')).toHaveValue('3.75')
  await expect(page.getByLabel('同任务时长偏差（%）')).toHaveValue('20')
  await expect(page.getByLabel('最小差分数')).toHaveValue('8')
  await page.getByRole('button', { name: '恢复默认值' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('settings near the top, editable before import, and readable actions', async ({ page }) => {
  await page.setViewportSize({ width: 1518, height: 993 })
  const settings = page.locator('nav .settings')
  await expect(page.locator('nav button').nth(1)).toHaveText('检测设置')
  await expect(settings).toBeEnabled()
  expect((await settings.boundingBox())!.y).toBeLessThan(160)
  await settings.press('Enter')
  await expect(settings).toHaveAttribute('aria-current', 'page')
  await expect(page.getByText('应用并重新分析')).toHaveCount(0)
  const middle = page.getByLabel('中段低变化最短时长（秒）')
  await expect(middle).toHaveCSS('font-size', '15px')
  await expect(page.locator('.fields label').first()).toHaveCSS('font-size', '15px')
  await expect(page.locator('.prefGroup p').first()).toHaveCSS('font-size', '14px')
  await middle.fill('1.25')
  await open(page, 'work/video-demo')
  const overview = page.locator('div.overview')
  for (const name of ['查看全部', '重新检查视频', '数据集详情', '示教列表']) {
    const link = overview.getByRole('button', { name, exact: true })
    await expect(link).toHaveCSS('color', 'rgb(66, 55, 183)')
    await expect(link).toHaveCSS('font-size', '14px')
  }
  await overview.getByText('查看全部').click()
  await expect(page.locator('.listing')).toBeVisible()
  await settings.click()
  await expect(middle).toHaveValue('1.25')
  await expect(page.locator('.fields .changed')).toHaveCount(0)
  await expect(page.getByText('应用并重新分析')).toBeVisible()
  for (const width of [1518, 1024, 981, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 993 })
    expect(
      await page.evaluate(
        () =>
          document.documentElement.scrollWidth <= innerWidth &&
          Array.from(document.querySelectorAll('.fields label')).every(
            (label) =>
              label.querySelector('span')!.getBoundingClientRect().right <=
              label.querySelector('input')!.getBoundingClientRect().left,
          ),
      ),
    ).toBe(true)
  }
})

test('language, zoom and collapsed sidebar persist independently of detection settings', async ({
  page,
}) => {
  await nav(page, '检测设置')
  await page.getByLabel('同任务时长偏差（%）').fill('18')
  await page.getByLabel('收起侧栏').click()
  await page.getByRole('button', { name: '界面设置' }).press('Enter')
  const credit = page.getByRole('region', { name: '关于 RoboLens' })
  await expect(credit).toBeVisible()
  await expect(credit).toContainText('RoboLens 由董昱棋开发。')
  await page.getByLabel('语言').selectOption('en')
  await expect(page.getByRole('region', { name: 'About RoboLens' })).toContainText(
    'RoboLens was developed by 董昱棋.',
  )
  await page.getByLabel('Zoom interface in').click()
  await expect(page.getByLabel('Interface zoom')).toHaveValue('110')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Interface settings' })).toBeFocused()
  await expect(page.getByLabel('Duration deviation (%)')).toHaveValue('18')
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Open local dataset' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await expect(page.locator('html')).toHaveCSS('zoom', '1.1')
  await page.getByLabel('Expand sidebar').click()
  await nav(page, 'Detection settings')
  await expect(page.getByLabel('Duration deviation (%)')).toHaveValue('18')
  await page.getByRole('button', { name: 'Restore defaults' }).click()
  await expect(page.getByLabel('Duration deviation (%)')).toHaveValue('20')
  await page.getByRole('button', { name: 'Interface settings' }).click()
  await expect(page.getByLabel('Interface zoom')).toHaveValue('110')
  await page.getByLabel('Reset to 100%').click()
  await page.getByLabel('Language').selectOption('zh-CN')
  await page.keyboard.press('Escape')
  await expect(page.locator('html')).toHaveCSS('zoom', '1')
  await expect(page.getByLabel('同任务时长偏差（%）')).toHaveValue('20')
})

test('live language switch keeps selected issue, review draft and frame targeting at both zoom limits', async ({
  page,
}) => {
  await open(page, 'work/video-demo')
  await nav(page, '异常中心')
  await page.getByLabel('类型', { exact: true }).selectOption('VID006')
  await page.getByText('定位', { exact: true }).click()
  await page.locator('.jumpReview').click()
  await page.getByLabel('复核备注', { exact: true }).fill('复核 note')
  const frame = await page.getByLabel('当前帧').inputValue()
  const requests: string[] = []
  page.on('request', (req) => {
    if (req.url().endsWith('/api/open') || req.url().includes('/api/frames/')) requests.push(req.url())
  })
  await page.getByRole('button', { name: '界面设置' }).click()
  await page.getByLabel('语言').selectOption('en')
  await page.keyboard.press('Escape')
  await expect(page.locator('.selectedIssue')).toContainText('Possible frozen image')
  await expect(page.locator('.selectedIssue')).toContainText('6/6 frame pairs changed')
  await expect(page.getByLabel('Review note', { exact: true })).toHaveValue('复核 note')
  const slider = page.getByLabel('Current frame')
  await expect(slider).toHaveValue(frame)
  const canvas = page.locator('canvas')
  const last = Number(await slider.getAttribute('max'))
  for (const [level, fraction] of [
    [125, 0.32],
    [80, 0.74],
  ]) {
    await page.getByRole('button', { name: 'Interface settings' }).click()
    await page.getByLabel('Interface zoom').selectOption(String(level))
    await expect(
      page.getByLabel(level === 125 ? 'Zoom interface in' : 'Zoom interface out'),
    ).toBeDisabled()
    await page.keyboard.press('Escape')
    await canvas.scrollIntoViewIfNeeded()
    const rect = (await canvas.boundingBox())!
    const target = Math.round(last * fraction)
    const x = rect.x + (62 * level) / 100 + ((rect.width - (82 * level) / 100) * target) / last
    await page.mouse.click(x, rect.y + rect.height / 2)
    await expect(slider).toHaveValue(String(target))
  }
  expect(requests).toEqual([])
})

test('invalid display preferences fall back safely and narrow headers stay usable', async ({ page }) => {
  await page.evaluate(() =>
    localStorage.setItem(
      'robolens.display.v1',
      JSON.stringify({ language: 'xx', zoom: 0, compact: 'false' }),
    ),
  )
  await page.reload()
  await expect(page.getByLabel('收起侧栏')).toBeVisible()
  await open(page, 'work/video-demo')
  await page.getByRole('button', { name: '界面设置' }).click()
  await expect(page.getByLabel('界面缩放')).toHaveValue('100')
  await page.getByLabel('语言').selectOption('en')
  await page.getByLabel('Interface zoom').selectOption('125')
  await page.keyboard.press('Escape')
  for (const width of [1280, 981, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 740 })
    await expect(page.getByRole('button', { name: 'Open dataset' })).toBeInViewport()
    await expect(page.getByRole('button', { name: 'Export report' })).toBeInViewport()
    await page.getByRole('button', { name: 'Interface settings' }).click()
    const d = page.getByRole('dialog')
    expect(await d.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true)
    await page.keyboard.press('Escape')
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
})

test('Windows drive selection uses native child paths and remains usable on narrow screens', async ({
  page,
}) => {
  const drives = ['C:\\', 'D:\\']
  const child = 'D:\\示教 数据'
  const requests: string[] = []
  await page.route('**/api/folders', async (route) => {
    const { path } = route.request().postDataJSON()
    requests.push(path)
    const current = requests.length === 1 ? drives[0] : path
    await route.fulfill({
      json: {
        path: current,
        parent: current.slice(0, 3),
        drive: current.slice(0, 3),
        drives,
        dataset: current === child,
        items: current === drives[1] ? [{ name: '示教 数据', path: child, dataset: true }] : [],
      },
    })
  })
  await page.setViewportSize({ width: 360, height: 740 })
  await page.getByRole('button', { name: '打开数据集' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('驱动器').selectOption('D:\\')
  await dialog.getByText('示教 数据').click()
  await expect(dialog.getByLabel('本地目录')).toHaveValue(child)
  await expect(dialog.locator('.current')).toBeVisible()
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true)
  await dialog.getByLabel('上一级目录').click()
  await expect(dialog.getByLabel('本地目录')).toHaveValue('D:\\')
  expect(requests.slice(1)).toEqual(['D:\\', child, 'D:\\'])
})
