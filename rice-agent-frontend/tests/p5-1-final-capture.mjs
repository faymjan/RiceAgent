/** TEST ONLY: deterministic six-state P5.1 final-fix review capture runtime. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'P5_1_runtime', 'final_candidate')
const outputDir = resolve(root, 'screenshots')
await mkdir(outputDir, { recursive: true })
const base = 'http://127.0.0.1:58258/'
const shot = (file, width, height, route, state, expectedObject, expectedSelector, prepare = 'none', scrollTarget = '') => ({ file, viewport: { width, height }, route, state, fixtureSource: 'tests/fixtures/p5-visual-harness.ts + tests/fixtures/final-ui-visual-fixture-backend.mjs (TEST ONLY)', expectedObject, expectedSelector, prepare, scrollState: scrollTarget ? `anchored:${scrollTarget}` : 'top/default', scrollTarget })
const matrix = [
  shot('01-unauthorized-1440.png', 1440, 900, '/expert/rgb', 'unauthorized', '当前生产范围不可访问', '.app-alert', 'unauthorized'),
  shot('02-unauthorized-390.png', 390, 844, '/expert/rgb', 'unauthorized', '当前生产范围不可访问', '.app-alert', 'unauthorized'),
  shot('03-m3m-fail-closed-1440-top.png', 1440, 900, '/expert/multispectral', 'fail_closed', '需要确认波段信息', '.tool-header__readiness', 'm3m'),
  shot('04-m3m-fail-closed-390-top.png', 390, 844, '/expert/multispectral', 'fail_closed', '需要确认波段信息', '.tool-header__readiness', 'm3m'),
  shot('05-m3m-readiness-detail-390.png', 390, 844, '/expert/multispectral', 'readiness_detail', '需要确认波段信息', '.data-readiness', 'm3m', '.data-readiness'),
  shot('06-rgb-ready-390-regression.png', 390, 844, '/expert/rgb', 'ready_regression', '服务正常', '.tool-header', 'rgb-ready'),
]

const browser = await chromium.launch({ headless: true })
const manifest = []
let staleFrameScreenshotCount = 0
let expectedObjectVisualMismatchCount = 0

async function stable(page, selector) {
  await page.waitForFunction(target => { const element = document.querySelector(target); if (!element) return false; const first = element.getBoundingClientRect(); return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => { const second = element.getBoundingClientRect(); resolve(Math.abs(first.x - second.x) < .5 && Math.abs(first.y - second.y) < .5 && Math.abs(first.width - second.width) < .5 && Math.abs(first.height - second.height) < .5) }))) }, selector)
}
async function selectContext(page) { const selects = page.locator('.context-selector select'); await selects.nth(0).selectOption('farm_visual_001'); await selects.nth(1).selectOption('field_visual_001'); await selects.nth(2).selectOption('season_visual_001') }
async function prepare(page, kind) {
  if (kind === 'unauthorized' || kind === 'none') return
  await selectContext(page)
  if (kind === 'm3m') { await page.locator('.asset-selector select').selectOption('asset_visual_m3m001'); await page.locator('.tool-header__readiness').waitFor({ state: 'visible', timeout: 15000 }); return }
  if (kind === 'rgb-ready') { await page.locator('.asset-selector select').selectOption('asset_visual_rgb001'); await page.getByRole('button', { name: '检查分析条件' }).click(); await page.getByText('分析条件已准备完成', { exact: false }).filter({ visible: true }).first().waitFor({ state: 'visible', timeout: 15000 }) }
}
async function capture(item) {
  const context = await browser.newContext({ viewport: item.viewport, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage(); const consoleErrors = []; const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) }); page.on('pageerror', error => pageErrors.push(String(error)))
  try {
    const fixtureState = item.prepare === 'unauthorized' ? 'unauthorized' : ''
    const url = `${base}?route=${encodeURIComponent(item.route)}${fixtureState ? `&fixtureState=${fixtureState}` : ''}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 }); await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 }); await page.locator('.professional-tool').waitFor({ state: 'visible', timeout: 15000 }); await prepare(page, item.prepare)
    await page.evaluate(() => window.scrollTo(0, 0)); if (item.scrollTarget) await page.locator(item.scrollTarget).scrollIntoViewIfNeeded()
    const expected = page.locator(item.expectedSelector).filter({ hasText: item.expectedObject }).first(); await expected.waitFor({ state: 'visible', timeout: 15000 }); await page.waitForFunction(() => document.fonts.status === 'loaded'); await page.evaluate(() => document.fonts.ready); if (await page.locator('.app-skeleton:visible').count()) throw new Error('Loading skeleton remained visible at capture boundary'); await stable(page, '.professional-tool')
    const before = await page.evaluate(() => ({ url: location.href, routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '', overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth, viewport: { width: innerWidth, height: innerHeight }, bodyText: document.body.innerText }))
    if ((!before.url.includes(encodeURIComponent(item.route)) && !before.url.includes(item.route)) || before.state !== 'ready') throw new Error(`Capture precondition failed: ${JSON.stringify(before)}`)
    if (item.state === 'unauthorized' && /\b403\b|Farm\s*\/\s*Field\s*\/\s*Season|Forbidden|Unauthorized|endpoint|API|permission scope|backend|盐城智慧稻作示范农场|东区一号田/i.test(before.bodyText)) throw new Error('Unauthorized UI leaked transport or protected object copy')
    const box = await expected.boundingBox(); const inViewport = Boolean(box && box.width > 2 && box.height > 2 && box.x + box.width > 0 && box.x < item.viewport.width && box.y + box.height > 0 && box.y < item.viewport.height)
    if (!inViewport) { expectedObjectVisualMismatchCount += 1; throw new Error(`Expected object is outside screenshot viewport: ${item.expectedObject}`) }
    const pixels = await page.screenshot({ path: resolve(outputDir, item.file), animations: 'disabled' }); const pixelProof = await expected.screenshot(); const after = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (after.routeName !== before.routeName || after.state !== 'ready' || !(await expected.isVisible())) { staleFrameScreenshotCount += 1; throw new Error('DOM/pixel parity sanity check failed') }
    manifest.push({ ...item, url, consoleErrors, pageErrors, horizontalOverflow: before.overflow, expectedVisibleInViewport: inViewport, screenshotSha256: createHash('sha256').update(pixels).digest('hex'), pixelProofSha256: createHash('sha256').update(pixelProof).digest('hex') })
  } finally { await context.close() }
}
try { for (const item of matrix) await capture(item) } finally { await browser.close() }
const domPixelParity = manifest.length === matrix.length && staleFrameScreenshotCount === 0 && expectedObjectVisualMismatchCount === 0 ? 'PASS' : 'FAIL'
await writeFile(resolve(outputDir, 'SCREENSHOT_MANIFEST.json'), JSON.stringify({ generatedAt: new Date().toISOString(), screenshotCount: manifest.length, staleFrameScreenshotCount, expectedObjectVisualMismatchCount, domPixelParity, screenshots: manifest }, null, 2))
console.log(`P5_1_FINAL_CAPTURE_COMPLETE=${manifest.length}`); console.log(`VISUAL_CAPTURE_DOM_PIXEL_PARITY=${domPixelParity}`); console.log(`STALE_FRAME_SCREENSHOT_COUNT=${staleFrameScreenshotCount}`); console.log(`SCREENSHOT_EXPECTED_OBJECT_VISUAL_MISMATCH_COUNT=${expectedObjectVisualMismatchCount}`)
