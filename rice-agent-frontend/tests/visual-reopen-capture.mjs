/** TEST ONLY: deterministic Visual Reopen capture runtime. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'VISUAL_REOPEN_runtime')
const outputDir = resolve(root, 'screenshots')
await mkdir(outputDir, { recursive: true })

const p6Base = 'http://127.0.0.1:58240/tests/fixtures/final-ui-visual-fixture-harness.html'
const p5Base = 'http://127.0.0.1:58258/'
const shot = (file, width, height, route, expected, target, runtime = 'p6', query = '', scrollTarget = '') => ({ file, width, height, route, expected, target, runtime, query, scrollTarget })
const matrix = [
  shot('01-farms-collection-1440.png', 1440, 900, '/farms', '可继续工作的田块', '.farms-page__hierarchy'),
  shot('02-field-overview-1440.png', 1440, 900, '/fields/field_visual_001', '围绕 东区一号田 继续工作', '.field-page__workspace'),
  shot('03-field-data-1440.png', 1440, 900, '/fields/field_visual_001?tab=data', '田块数据', '.field-page__workspace'),
  shot('04-field-records-1440.png', 1440, 900, '/fields/field_visual_001?tab=records', '生产记录', '.field-page__workspace'),
  shot('05-field-results-1440.png', 1440, 900, '/fields/field_visual_001?tab=results', '当前田块成果', '.field-page__workspace'),
  shot('06-results-center-1440.png', 1440, 900, '/results', '可读成果', '.result-list'),
  shot('07-result-detail-1440.png', 1440, 900, '/results/alg_result_cultivation001', '栽培方案', '.result-detail-page__panel'),
  shot('08-task-detail-1440.png', 1440, 900, '/tasks/alg_task_rgb001', '当前状态', '.task-detail-overview'),
  shot('09-tools-index-1440.png', 1440, 900, '/expert', '专业工具', '.expert-index__rows', 'p5'),
  shot('10-cultivation-tool-1440.png', 1440, 900, '/expert/cultivation', '栽培方案', '.data-readiness', 'p5'),
  shot('11-phenology-tool-1440.png', 1440, 900, '/expert/phenology', '生育期预测', '.data-readiness', 'p5'),
  shot('12-rgb-tool-1440.png', 1440, 900, '/expert/rgb', 'RGB 追肥处方', '.data-readiness', 'p5'),
  shot('13-m3m-blocked-tool-1440.png', 1440, 900, '/expert/multispectral', '需要确认波段信息', '.data-readiness', 'p5', '', '.data-readiness'),
  shot('14-satellite-tool-1440.png', 1440, 900, '/expert/satellite', '卫星追肥处方', '.data-readiness', 'p5'),
  shot('15-field-context-rail-1920.png', 1920, 1080, '/fields/field_visual_001', '东区一号田', '.field-page__workspace'),
  shot('16-result-context-rail-1920.png', 1920, 1080, '/results/alg_result_rgb001', 'RGB 追肥处方', '.result-detail-page__panel'),
  shot('17-tool-context-rail-1920.png', 1920, 1080, '/expert/rgb', 'RGB 追肥处方', '.data-readiness', 'p5'),
  shot('18-farms-1024.png', 1024, 900, '/farms', '可继续工作的田块', '.farms-page__hierarchy'),
  shot('19-result-detail-1024.png', 1024, 900, '/results/alg_result_cultivation001', '栽培方案', '.result-detail-page__panel'),
  shot('20-tool-detail-1024.png', 1024, 900, '/expert/rgb', 'RGB 追肥处方', '.data-readiness', 'p5'),
  shot('21-farms-390.png', 390, 844, '/farms', '可继续工作的田块', '.farms-page__hierarchy'),
  shot('22-field-overview-390.png', 390, 844, '/fields/field_visual_001', '东区一号田', '.field-page__workspace'),
  shot('23-field-data-390.png', 390, 844, '/fields/field_visual_001?tab=data', '田块数据', '.field-page__workspace'),
  shot('24-results-center-390.png', 390, 844, '/results', '可读成果', '.result-list'),
  shot('25-result-detail-390.png', 390, 844, '/results/alg_result_cultivation001', '栽培方案', '.result-detail-page__panel'),
  shot('26-tools-index-390.png', 390, 844, '/expert', '专业工具', '.expert-index__rows', 'p5'),
  shot('27-tool-detail-ready-390.png', 390, 844, '/expert/rgb', '分析条件已准备完成', '.data-readiness', 'p5', '', '.data-readiness'),
  shot('28-m3m-blocked-390.png', 390, 844, '/expert/multispectral', '需要确认波段信息', '.data-readiness', 'p5', '', '.data-readiness'),
  shot('29-assistant-conversation-1440.png', 1440, 900, '/assistant/c/visual-conversation-001', 'RGB 追肥处方', '.assistant-page'),
  shot('30-assistant-conversation-390.png', 390, 844, '/assistant/c/visual-conversation-001', 'RGB 追肥处方', '.assistant-page'),
  shot('31-assistant-homepage-1440.png', 1440, 900, '/assistant', '今天想完成什么生产任务', '.workbench-home', 'p6', '&home=1'),
  shot('32-assistant-homepage-390.png', 390, 844, '/assistant', '今天想完成什么生产任务', '.workbench-home', 'p6', '&home=1'),
  shot('33-primary-sidebar-1440.png', 1440, 900, '/farms', 'Rice Agent', '.global-sidebar'),
  shot('34-shell-workspace-separation-1440.png', 1440, 900, '/fields/field_visual_001', '东区一号田', '.app-shell__workspace'),
  shot('35-shell-workspace-separation-1024.png', 1024, 900, '/fields/field_visual_001', '东区一号田', '.app-shell__workspace'),
  shot('36-compact-topbar-768.png', 768, 900, '/farms', '我的农田', '.app-shell__top-context'),
  shot('37-secondary-navigation-1440.png', 1440, 900, '/results', '已完成成果', '.analysis-page-shell__navigation'),
  shot('38-context-rail-1920.png', 1920, 1080, '/results/alg_result_rgb001', '当前上下文', '.app-sidecar-shell'),
]

const browser = await chromium.launch({ headless: true })
const manifest = []
let staleFrameScreenshotCount = 0

async function stableRect(page, selector) {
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

async function prepareToolState(page, item) {
  if (item.runtime !== 'p5' || item.route === '/expert') return
  const satellite = item.route.includes('satellite')
  const fieldId = satellite ? 'field_visual_002' : 'field_visual_001'
  const seasonId = satellite ? 'season_visual_002' : 'season_visual_001'
  const contextSelects = page.locator('.context-selector select')
  await contextSelects.nth(1).selectOption(fieldId)
  await contextSelects.nth(2).selectOption(seasonId)
  if (item.route.includes('/rgb')) await page.locator('.asset-selector select').selectOption('asset_visual_rgb001')
  if (item.route.includes('/multispectral')) await page.locator('.asset-selector select').selectOption('asset_visual_m3m001')
  if (satellite && await page.locator('.asset-selector select').count()) await page.locator('.asset-selector select').selectOption('asset_visual_sat001')
  if (item.route.includes('cultivation') || item.route.includes('phenology') || item.route.includes('/rgb')) {
    const check = page.getByRole('button', { name: '检查分析条件' })
    await check.waitFor({ state: 'visible' })
    await check.click()
    await page.getByText('分析条件已准备完成', { exact: false }).filter({ visible: true }).first().waitFor({ state: 'visible', timeout: 15000 })
  }
  if (item.route.includes('/multispectral')) await page.getByText('需要确认波段信息', { exact: false }).filter({ visible: true }).first().waitFor({ state: 'visible', timeout: 15000 })
}

async function capture(item) {
  const context = await browser.newContext({ viewport: { width: item.width, height: item.height }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []
  const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(String(error)))
  try {
    const base = item.runtime === 'p5' ? p5Base : p6Base
    const url = `${base}?route=${encodeURIComponent(item.route)}${item.query}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 })
    await page.locator(item.target).first().waitFor({ state: 'visible', timeout: 15000 })
    await prepareToolState(page, item)
    await page.evaluate(() => window.scrollTo(0, 0))
    if (item.scrollTarget) await page.locator(item.scrollTarget).first().scrollIntoViewIfNeeded()
    await page.getByText(item.expected, { exact: false }).filter({ visible: true }).first().waitFor({ state: 'visible', timeout: 15000 })
    await page.waitForFunction(() => document.fonts.status === 'loaded')
    await page.evaluate(() => document.fonts.ready)
    await page.locator('.app-skeleton').waitFor({ state: 'detached', timeout: 15000 }).catch(() => {})
    if (await page.locator('.app-skeleton:visible').count()) throw new Error('Loading skeleton remained visible at capture boundary')
    await stableRect(page, item.target)
    const expectedLocator = page.getByText(item.expected, { exact: false }).filter({ visible: true }).first()
    const before = await page.evaluate(target => ({
      currentUrl: location.href,
      title: document.title,
      routeName: document.body.dataset.visualRoute || '',
      visibleH1: [...document.querySelectorAll('h1')].find(node => node.getBoundingClientRect().width > 0)?.textContent?.trim() || '',
      selectedNavText: [...document.querySelectorAll('[aria-current="page"], [aria-selected="true"], .router-link-active')].filter(node => node.getBoundingClientRect().width > 0).map(node => node.textContent?.trim()).filter(Boolean).slice(0, 4),
      bodyState: document.body.dataset.visualState || '',
      viewport: { width: innerWidth, height: innerHeight },
      targetSelector: target,
      timestamp: new Date().toISOString(),
      overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    }), item.target)
    if (!before.currentUrl.includes(encodeURIComponent(item.route)) && !before.currentUrl.includes(item.route)) throw new Error(`Route mismatch before capture: ${before.currentUrl}`)
    if (before.bodyState !== 'ready') throw new Error(`Body is not ready: ${before.bodyState}`)
    const filePath = resolve(outputDir, item.file)
    const pixels = await page.screenshot({ path: filePath, animations: 'disabled' })
    const expectedBox = await expectedLocator.boundingBox()
    if (!expectedBox || expectedBox.width < 2 || expectedBox.height < 2) throw new Error(`Expected pixel target is not measurable: ${item.expected}`)
    const pixelProof = await expectedLocator.screenshot()
    if (pixelProof.length < 100) throw new Error(`Expected pixel target rendered blank: ${item.expected}`)
    const after = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (after.routeName !== before.routeName || after.state !== 'ready' || !(await expectedLocator.isVisible())) {
      staleFrameScreenshotCount += 1
      throw new Error('DOM/pixel parity sanity check failed after capture')
    }
    manifest.push({ ...item, url, ...before, consoleErrors, pageErrors, screenshotHash: createHash('sha256').update(pixels).digest('hex'), pixelProofHash: createHash('sha256').update(pixelProof).digest('hex'), horizontalOverflow: before.overflow })
  } finally {
    await context.close()
  }
}

try {
  for (const item of matrix) await capture(item)
} finally {
  await browser.close()
}

await writeFile(resolve(outputDir, 'SCREENSHOT_MANIFEST.json'), JSON.stringify({ screenshotCount: manifest.length, staleFrameScreenshotCount, domPixelParity: manifest.length === matrix.length && staleFrameScreenshotCount === 0 ? 'PASS' : 'FAIL', screenshots: manifest }, null, 2))
console.log(`VISUAL_REOPEN_CAPTURE_COMPLETE=${manifest.length}`)
console.log(`STALE_FRAME_SCREENSHOT_COUNT=${staleFrameScreenshotCount}`)
