/** TEST ONLY: deterministic P6 Knowledge / Evidence / Admin review capture runtime. */
import { createHash } from 'node:crypto'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'P6_runtime', 'final_candidate')
const outputDir = resolve(root, 'screenshots')
await mkdir(outputDir, { recursive: true })
const base = 'http://127.0.0.1:58262/'
const shot = (file, width, route, state, expectedObject, expectedSelector, action = 'none', fixtureState = '', scrollTarget = '') => ({ file, viewport: { width, height: width <= 390 ? 844 : 900 }, route, state, fixtureSource: 'tests/fixtures/final-ui-visual-fixture-harness.ts + tests/fixtures/final-ui-visual-fixture-backend.mjs (TEST ONLY)', expectedObject, expectedSelector, action, fixtureState, scrollState: scrollTarget ? `anchored:${scrollTarget}` : 'top/default', scrollTarget })
const matrix = [
  shot('01-knowledge-search-1440.png', 1440, '/knowledge', 'library', '知识资料', '.knowledge-page'),
  shot('02-knowledge-search-results-1440.png', 1440, '/knowledge?q=追肥', 'search-results', '页级依据可用', '.knowledge-page__reading'),
  shot('03-knowledge-search-empty-1440.png', 1440, '/knowledge?q=无匹配资料', 'search-empty', '没有找到匹配资料', '.app-empty-state', 'none', 'knowledge-empty'),
  shot('04-source-detail-page-level-1440.png', 1440, '/knowledge?q=追肥', 'page-level', '页级依据可用', '.knowledge-page__reading'),
  shot('05-source-detail-source-level-1440.png', 1440, '/knowledge', 'source-level', '暂无可信页码', '.knowledge-page__reading'),
  shot('06-evidence-detail-page-level-1440.png', 1440, '/knowledge?q=追肥', 'evidence-page-level', '此资料已返回可信页码', '.knowledge-page__evidence-detail', 'open-page-evidence'),
  shot('07-evidence-detail-source-level-1440.png', 1440, '/knowledge', 'evidence-source-level', '当前资料只能确认来源', '.knowledge-page__evidence-detail', 'open-source-evidence'),
  shot('08-knowledge-origin-assistant-1440.png', 1440, '/knowledge?origin=assistant', 'origin-assistant', '返回智能助手', '.app-page-header__actions'),
  shot('09-knowledge-origin-result-1440.png', 1440, '/knowledge?origin=result', 'origin-result', '返回成果', '.app-page-header__actions'),
  shot('10-knowledge-degraded-1440.png', 1440, '/knowledge', 'degraded', '资料暂时不可用', '.app-alert', 'none', 'knowledge-degraded'),
  shot('11-admin-governance-index-1440.png', 1440, '/admin', 'admin-index', '知识与来源', '.admin-governance'),
  shot('12-admin-source-governance-detail-1440.png', 1440, '/admin', 'admin-detail', '来源详情', '.admin-governance__detail', 'open-admin-detail'),
  shot('13-admin-unauthorized-1440.png', 1440, '/admin', 'admin-unauthorized', '无权访问此页面', '.app-empty-state', 'none', 'admin-unauthorized'),
  shot('14-knowledge-context-rail-1920.png', 1920, '/knowledge', 'context-rail', '依据', '.knowledge-context-panel'),
  shot('15-admin-secondary-navigation-1920.png', 1920, '/admin', 'admin-secondary-navigation', '知识与来源', '.admin-governance'),
  shot('16-knowledge-search-1024.png', 1024, '/knowledge', 'library', '知识资料', '.knowledge-page'),
  shot('17-source-detail-1024.png', 1024, '/knowledge?q=追肥', 'page-level', '页级依据可用', '.knowledge-page__reading'),
  shot('18-knowledge-search-768.png', 768, '/knowledge', 'library', '知识资料', '.knowledge-page'),
  shot('19-knowledge-search-390.png', 390, '/knowledge', 'library', '知识资料', '.knowledge-page'),
  shot('20-search-results-390.png', 390, '/knowledge?q=追肥', 'search-results', '页级依据可用', '.knowledge-page__reading', 'open-mobile-reading'),
  shot('21-source-detail-390.png', 390, '/knowledge', 'source-level', '暂无可信页码', '.knowledge-page__reading', 'open-mobile-reading'),
  shot('22-evidence-sheet-page-level-390.png', 390, '/knowledge?q=追肥', 'evidence-page-level', '此资料已返回可信页码', '.knowledge-page__evidence-detail', 'open-mobile-page-evidence'),
  shot('23-evidence-sheet-source-level-390.png', 390, '/knowledge', 'evidence-source-level', '当前资料只能确认来源', '.knowledge-page__evidence-detail', 'open-mobile-source-evidence'),
  shot('24-knowledge-degraded-390.png', 390, '/knowledge', 'degraded', '资料暂时不可用', '.app-alert', 'none', 'knowledge-degraded'),
  shot('25-admin-governance-390.png', 390, '/admin', 'admin-index', '知识与来源', '.admin-governance'),
  shot('26-admin-unauthorized-390.png', 390, '/admin', 'admin-unauthorized', '无权访问此页面', '.app-empty-state', 'none', 'admin-unauthorized'),
]

const captureFrom = Number(process.env.P6_CAPTURE_FROM || 0); const captureTo = Number(process.env.P6_CAPTURE_TO || matrix.length)
let previous = { screenshots: [], staleFrameScreenshotCount: 0, expectedObjectVisualMismatchCount: 0 }
if (captureFrom > 0) { try { previous = JSON.parse(await readFile(resolve(outputDir, 'SCREENSHOT_MANIFEST.json'), 'utf8')) } catch {} }
const browser = await chromium.launch({ headless: true }); const manifest = previous.screenshots; let staleFrameScreenshotCount = previous.staleFrameScreenshotCount; let expectedObjectVisualMismatchCount = previous.expectedObjectVisualMismatchCount
async function stable(page, selector) { await page.waitForFunction(target => { const element = document.querySelector(target); if (!element) return false; const first = element.getBoundingClientRect(); return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => { const second = element.getBoundingClientRect(); resolve(Math.abs(first.x - second.x) < .5 && Math.abs(first.y - second.y) < .5 && Math.abs(first.width - second.width) < .5 && Math.abs(first.height - second.height) < .5) }))) }, selector) }
async function action(page, name) { if (name.startsWith('open-mobile-')) await page.locator('.knowledge-page__list button').first().click(); if (name === 'open-page-evidence' || name === 'open-mobile-page-evidence') { await page.getByRole('button', { name: '查看页级依据' }).click(); await page.locator('.knowledge-page__evidence-detail').waitFor({ state: 'visible' }); } if (name === 'open-source-evidence' || name === 'open-mobile-source-evidence') { await page.getByRole('button', { name: '查看来源说明' }).click(); await page.locator('.knowledge-page__evidence-detail').waitFor({ state: 'visible' }); } if (name === 'open-admin-detail') { await page.locator('.admin-governance__ledger button').first().click(); await page.locator('.admin-governance__detail').waitFor({ state: 'visible' }); } }
async function capture(item) {
  console.log(`P6_CAPTURE_START=${item.file}`)
  const context = await browser.newContext({ viewport: item.viewport, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' }); const page = await context.newPage(); const consoleErrors = []; const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) }); page.on('pageerror', error => pageErrors.push(String(error)))
  try {
    const url = `${base}?route=${encodeURIComponent(item.route)}${item.fixtureState ? `&fixtureState=${encodeURIComponent(item.fixtureState)}` : ''}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 }); await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 }); const initialSelector = item.route.startsWith('/knowledge') ? '.knowledge-page' : item.route.startsWith('/admin') && !item.state.includes('unauthorized') ? '.admin-governance' : '.app-empty-state'; await page.locator(initialSelector).waitFor({ state: 'visible', timeout: 20000 }); await action(page, item.action)
    if (item.scrollTarget) await page.locator(item.scrollTarget).scrollIntoViewIfNeeded(); if (item.action.startsWith('open-')) await page.locator(item.expectedSelector).scrollIntoViewIfNeeded(); if (item.action.startsWith('open-mobile-')) await page.evaluate(() => { const detail = document.querySelector('.knowledge-page__reading'); if (detail) window.scrollTo({ top: Math.max(0, detail.getBoundingClientRect().top + window.scrollY - 72), behavior: 'instant' }) }); await page.waitForFunction(() => document.fonts.status === 'loaded'); await page.evaluate(() => document.fonts.ready); if (await page.locator('.app-skeleton:visible').count()) throw new Error('Loading skeleton remained visible at capture boundary')
    const expected = page.locator(item.expectedSelector).filter({ hasText: item.expectedObject }).first(); await expected.waitFor({ state: 'visible', timeout: 10000 }); await stable(page, item.expectedSelector)
    const before = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '', overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth, bodyText: document.body.innerText }))
    if (before.state !== 'ready') throw new Error(`Capture precondition failed: ${JSON.stringify(before)}`)
    if (item.state.includes('unauthorized') && /\b403\b|Forbidden|Unauthorized|endpoint|permission scope|backend|盐城智慧稻作示范农场|东区一号田/i.test(before.bodyText)) throw new Error('Unauthorized UI leaked transport or protected object copy')
    const box = await expected.boundingBox(); const inViewport = Boolean(box && box.width > 2 && box.height > 2 && box.x + box.width > 0 && box.x < item.viewport.width && box.y + box.height > 0 && box.y < item.viewport.height)
    if (!inViewport) { expectedObjectVisualMismatchCount += 1; throw new Error(`Expected object is outside screenshot viewport: ${item.expectedObject}`) }
    const pixels = await page.screenshot({ path: resolve(outputDir, item.file), animations: 'disabled' }); const pixelProof = await expected.screenshot(); const after = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (after.routeName !== before.routeName || after.state !== 'ready' || !(await expected.isVisible())) { staleFrameScreenshotCount += 1; throw new Error('DOM/pixel parity sanity check failed') }
    manifest.push({ ...item, url, consoleErrors, pageErrors, horizontalOverflow: before.overflow, expectedVisibleInViewport: inViewport, screenshotSha256: createHash('sha256').update(pixels).digest('hex'), pixelProofSha256: createHash('sha256').update(pixelProof).digest('hex') })
  } finally { await context.close() }
}
try { for (const item of matrix.slice(captureFrom, captureTo)) await capture(item) } finally { await browser.close() }
const domPixelParity = manifest.length === matrix.length && staleFrameScreenshotCount === 0 && expectedObjectVisualMismatchCount === 0 ? 'PASS' : 'FAIL'
await writeFile(resolve(outputDir, 'SCREENSHOT_MANIFEST.json'), JSON.stringify({ generatedAt: new Date().toISOString(), screenshotCount: manifest.length, staleFrameScreenshotCount, expectedObjectVisualMismatchCount, domPixelParity, screenshots: manifest }, null, 2))
console.log(`P6_FINAL_CAPTURE_COMPLETE=${manifest.length}`); console.log(`VISUAL_CAPTURE_DOM_PIXEL_PARITY=${domPixelParity}`); console.log(`STALE_FRAME_SCREENSHOT_COUNT=${staleFrameScreenshotCount}`); console.log(`SCREENSHOT_EXPECTED_OBJECT_VISUAL_MISMATCH_COUNT=${expectedObjectVisualMismatchCount}`)
