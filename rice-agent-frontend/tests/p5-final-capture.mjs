/** TEST ONLY: deterministic P5 Professional Tools final-review capture runtime. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'P5_runtime', 'final_candidate')
const outputDir = resolve(root, 'screenshots')
await mkdir(outputDir, { recursive: true })

const base = 'http://127.0.0.1:58258/'
const shot = (file, width, height, route, state, expected, prepare = 'none', scrollTarget = '') => ({ file, viewport: { width, height }, route, state, fixtureSource: 'tests/fixtures/p5-visual-harness.ts + tests/fixtures/final-ui-visual-fixture-backend.mjs (TEST ONLY)', expectedObject: expected, prepare, scrollState: scrollTarget ? `anchored:${scrollTarget}` : 'top/default', scrollTarget })
const matrix = [
  shot('01-tools-index-1440.png', 1440, 900, '/expert', 'index', '专业工具'),
  shot('02-cultivation-ready-1440.png', 1440, 900, '/expert/cultivation', 'ready', '分析条件已准备完成', 'ready'),
  shot('03-cultivation-parameters-1440.png', 1440, 900, '/expert/cultivation', 'parameters', '参数设置', 'ready', '.planning-preferences'),
  shot('04-phenology-ready-1440.png', 1440, 900, '/expert/phenology', 'ready', '分析条件已准备完成', 'ready'),
  shot('05-uav-rgb-auto-1440.png', 1440, 900, '/expert/rgb', 'auto', '自动模式沿用受控工具的既有设置', 'ready', '.standard-parameters'),
  shot('06-uav-rgb-user-range-1440.png', 1440, 900, '/expert/rgb', 'user_range', '最低 kg/亩', 'user-range', '.standard-parameters'),
  shot('07-uav-rgb-user-range-validation-error-1440.png', 1440, 900, '/expert/rgb', 'user_range_validation_error', '最低值不能高于最高值', 'range-error', '.standard-parameters'),
  shot('08-m3m-fail-closed-1440.png', 1440, 900, '/expert/multispectral', 'fail_closed', '需要确认波段信息', 'm3m', '.data-readiness'),
  shot('09-m3m-readiness-detail-1440.png', 1440, 900, '/expert/multispectral', 'readiness_detail', '需要确认波段信息', 'm3m', '.data-readiness'),
  shot('10-satellite-ready-1440.png', 1440, 900, '/expert/satellite', 'ready', '分析条件已准备完成', 'satellite-ready'),
  shot('11-context-missing-1440.png', 1440, 900, '/expert/rgb', 'context_missing', '尚未完成'),
  shot('12-asset-missing-degraded-1440.png', 1440, 900, '/expert/rgb', 'asset_missing_degraded', '暂不可用', 'context-no-asset'),
  shot('13-unauthorized-1440.png', 1440, 900, '/expert/rgb', 'unauthorized', '暂不可用', 'unauthorized'),
  shot('14-submit-task-created-handoff-1440.png', 1440, 900, '/expert/rgb', 'task_created', '任务已创建，可在任务记录中查看处理状态', 'submit-task', '.submit-area'),
  shot('15-task-success-result-readable-handoff-1440.png', 1440, 900, '/expert/cultivation', 'task_succeeded_result_readable', '查看已有成果', 'existing-result', '.submit-area'),
  shot('16-task-success-result-unreadable-handoff-1440.png', 1440, 900, '/expert/cultivation', 'task_succeeded_result_unreadable', '查看已有任务', 'completed-unreadable', '.submit-area'),
  shot('17-tool-workspace-context-rail-1920.png', 1920, 1080, '/expert/rgb', 'ready_context_rail', 'RGB 追肥处方', 'ready'),
  shot('18-tools-index-1024.png', 1024, 900, '/expert', 'index', '专业工具'),
  shot('19-uav-rgb-user-range-1024.png', 1024, 900, '/expert/rgb', 'user_range', '最低 kg/亩', 'user-range', '.standard-parameters'),
  shot('20-tool-detail-top-default-768.png', 768, 900, '/expert/cultivation', 'top_default', '栽培方案'),
  shot('21-tools-index-390.png', 390, 844, '/expert', 'index', '专业工具'),
  shot('22-cultivation-top-default-390.png', 390, 844, '/expert/cultivation', 'top_default', '栽培方案'),
  shot('23-uav-rgb-auto-390.png', 390, 844, '/expert/rgb', 'auto', '自动模式沿用受控工具的既有设置', 'ready', '.standard-parameters'),
  shot('24-uav-rgb-user-range-390.png', 390, 844, '/expert/rgb', 'user_range', '最低 kg/亩', 'user-range', '.standard-parameters'),
  shot('25-m3m-fail-closed-390.png', 390, 844, '/expert/multispectral', 'fail_closed', '需要确认波段信息', 'm3m'),
  shot('26-satellite-tool-390.png', 390, 844, '/expert/satellite', 'top_default', '卫星追肥处方'),
  shot('27-parameter-validation-error-390.png', 390, 844, '/expert/rgb', 'user_range_validation_error', '最低值不能高于最高值', 'range-error', '.standard-parameters'),
  shot('28-task-result-handoff-390.png', 390, 844, '/expert/cultivation', 'task_result_handoff', '查看已有成果', 'existing-result', '.submit-area'),
]

const browser = await chromium.launch({ headless: true })
const manifest = []
let staleFrameScreenshotCount = 0

async function waitStable(page, selector) {
  await page.waitForFunction(target => {
    const element = document.querySelector(target)
    if (!element) return false
    const first = element.getBoundingClientRect()
    return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => {
      const second = element.getBoundingClientRect()
      resolve(Math.abs(first.x - second.x) < .5 && Math.abs(first.y - second.y) < .5 && Math.abs(first.width - second.width) < .5 && Math.abs(first.height - second.height) < .5)
    })))
  }, selector)
}

async function selectContext(page, satellite = false) {
  const selects = page.locator('.context-selector select')
  await selects.nth(0).selectOption('farm_visual_001')
  if (satellite) {
    await selects.nth(1).selectOption('__no_field__')
    await selects.nth(2).selectOption('season_visual_002')
  } else {
    await selects.nth(1).selectOption('field_visual_001')
    await selects.nth(2).selectOption('season_visual_001')
  }
}

async function checkReady(page) {
  await page.getByRole('button', { name: '检查分析条件' }).click()
  await page.getByText('分析条件已准备完成', { exact: false }).filter({ visible: true }).first().waitFor({ state: 'visible', timeout: 15000 })
}

async function setUserRange(page, invalid = false) {
  await page.locator('.standard-parameters select').selectOption('USER_RANGE')
  const inputs = page.locator('.standard-parameters input')
  await inputs.nth(0).fill(invalid ? '18' : '12')
  await inputs.nth(1).fill(invalid ? '8' : '18')
}

async function prepare(page, item) {
  const kind = item.prepare
  if (kind === 'none' || kind === 'unauthorized') return
  if (kind === 'context-no-asset') { await selectContext(page); return }
  if (kind === 'm3m') {
    await selectContext(page)
    await page.locator('.asset-selector select').selectOption('asset_visual_m3m001')
    await page.getByText('需要确认波段信息', { exact: false }).filter({ visible: true }).first().waitFor({ state: 'visible', timeout: 15000 })
    return
  }
  if (kind === 'satellite-ready') {
    await selectContext(page, true)
    const aoi = page.locator('.aoi-input input[type=checkbox]')
    if (await aoi.count()) await aoi.check()
    await checkReady(page)
    return
  }
  await selectContext(page)
  if (item.route.includes('/rgb')) await page.locator('.asset-selector select').selectOption('asset_visual_rgb001')
  if (kind === 'ready' || kind === 'user-range' || kind === 'range-error' || kind === 'submit-task') await checkReady(page)
  if (kind === 'existing-result' || kind === 'completed-unreadable') {
    await page.getByRole('button', { name: '检查分析条件' }).click()
    await page.getByRole('button', { name: kind === 'existing-result' ? '查看已有成果' : '查看已有任务' }).waitFor({ state: 'visible', timeout: 15000 })
  }
  if (kind === 'user-range') await setUserRange(page)
  if (kind === 'range-error') await setUserRange(page, true)
  if (kind === 'submit-task') {
    await page.locator('.submit-area button').last().click()
    await page.getByText('任务已创建，可在任务记录中查看处理状态', { exact: false }).waitFor({ state: 'visible', timeout: 15000 })
  }
}

async function capture(item) {
  const context = await browser.newContext({ viewport: item.viewport, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []
  const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(String(error)))
  try {
    const fixture = item.prepare === 'unauthorized' ? 'unauthorized' : item.state === 'asset_missing_degraded' ? 'degraded' : item.prepare === 'existing-result' ? 'existing-result' : item.prepare === 'completed-unreadable' ? 'completed-unreadable' : ''
    const url = `${base}?route=${encodeURIComponent(item.route)}${fixture ? `&fixtureState=${fixture}` : ''}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 })
    await page.locator('.professional-tool, .expert-index__rows').first().waitFor({ state: 'visible', timeout: 15000 })
    await prepare(page, item)
    await page.evaluate(() => window.scrollTo(0, 0))
    if (item.scrollTarget) await page.locator(item.scrollTarget).first().scrollIntoViewIfNeeded()
    const expected = page.getByText(item.expectedObject, { exact: false }).filter({ visible: true }).first()
    await expected.waitFor({ state: 'visible', timeout: 15000 })
    await page.waitForFunction(() => document.fonts.status === 'loaded')
    await page.evaluate(() => document.fonts.ready)
    if (await page.locator('.app-skeleton:visible').count()) throw new Error('Loading skeleton remained visible at capture boundary')
    await waitStable(page, '.professional-tool, .expert-index__rows')
    const before = await page.evaluate(() => ({ url: location.href, routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '', overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth, viewport: { width: innerWidth, height: innerHeight } }))
    if ((!before.url.includes(encodeURIComponent(item.route)) && !before.url.includes(item.route)) || before.state !== 'ready') throw new Error(`Capture precondition failed: ${JSON.stringify(before)}`)
    const pixels = await page.screenshot({ path: resolve(outputDir, item.file), animations: 'disabled' })
    const box = await expected.boundingBox()
    if (!box || box.width < 2 || box.height < 2) throw new Error(`Expected object has no pixels: ${item.expectedObject}`)
    const pixelProof = await expected.screenshot()
    const after = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (after.routeName !== before.routeName || after.state !== 'ready' || !(await expected.isVisible())) { staleFrameScreenshotCount += 1; throw new Error('DOM/pixel parity sanity check failed') }
    manifest.push({ ...item, url, consoleErrors, pageErrors, horizontalOverflow: before.overflow, screenshotSha256: createHash('sha256').update(pixels).digest('hex'), pixelProofSha256: createHash('sha256').update(pixelProof).digest('hex') })
  } finally { await context.close() }
}

try { for (const item of matrix) await capture(item) } finally { await browser.close() }
const domPixelParity = manifest.length === matrix.length && staleFrameScreenshotCount === 0 ? 'PASS' : 'FAIL'
await writeFile(resolve(outputDir, 'SCREENSHOT_MANIFEST.json'), JSON.stringify({ generatedAt: new Date().toISOString(), screenshotCount: manifest.length, staleFrameScreenshotCount, domPixelParity, screenshots: manifest }, null, 2))
console.log(`P5_FINAL_CAPTURE_COMPLETE=${manifest.length}`)
console.log(`VISUAL_CAPTURE_DOM_PIXEL_PARITY=${domPixelParity}`)
console.log(`STALE_FRAME_SCREENSHOT_COUNT=${staleFrameScreenshotCount}`)
