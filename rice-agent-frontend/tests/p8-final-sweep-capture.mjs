/** TEST ONLY: deterministic P8 responsive / accessibility / visual-regression capture. */
import { createHash } from 'node:crypto'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'P8_runtime', 'final_candidate')
const outputDir = resolve(root, 'screenshots')
const boardDir = resolve(root, 'boards')
await mkdir(outputDir, { recursive: true })
await mkdir(boardDir, { recursive: true })

const base = 'http://127.0.0.1:58282/'
const field = 'field_visual_001'
const farm = 'farm_visual_001'
const season = 'season_visual_001'
const rgbAsset = 'asset_visual_rgb001'
const m3mAsset = 'asset_visual_m3m001'
const resultRgb = 'alg_result_rgb001'
const resultCultivation = 'alg_result_cultivation001'
const taskRgb = 'alg_task_rgb001'
const conversation = 'visual-conversation-001'
const ctx = `farm=${farm}&field=${field}&season=${season}`
const toolRoute = (tool, asset = '', extra = '') => `/expert/${tool}?${ctx}${asset ? `&asset=${asset}` : ''}${extra}`
const item = (file, width, route, expected, selector, fixtureState = '', setup = '') => ({ file, width, height: width === 1920 ? 1080 : width === 390 ? 844 : 900, route, expected, selector, fixtureState, setup })

const matrix = [
  item('01-assistant-homepage-1440.png', 1440, '/assistant', '今天想完成什么生产任务', '.workbench-home', '', 'home'),
  item('02-assistant-conversation-1440.png', 1440, `/assistant/c/${conversation}?${ctx}`, '智能助手', '.assistant-page'),
  item('03-assistant-homepage-390.png', 390, '/assistant', '今天想完成什么生产任务', '.workbench-home', '', 'home'),
  item('04-assistant-conversation-390.png', 390, `/assistant/c/${conversation}?${ctx}`, '智能助手', '.assistant-page'),
  item('05-farms-1440.png', 1440, '/farms', '可继续工作的田块', '.farms-page__hierarchy'),
  item('06-field-overview-1440.png', 1440, `/fields/${field}?season=${season}`, '围绕 东区一号田 继续工作', '.field-page__workspace'),
  item('07-field-data-1440.png', 1440, `/fields/${field}?tab=data&season=${season}`, '田块数据', '.field-page__workspace'),
  item('08-field-results-1440.png', 1440, `/fields/${field}?tab=results&season=${season}`, '当前田块成果', '.field-page__workspace'),
  item('09-field-overview-1024.png', 1024, `/fields/${field}?season=${season}`, '东区一号田', '.field-page__workspace'),
  item('10-field-data-768.png', 768, `/fields/${field}?tab=data&season=${season}`, '田块数据', '.field-page__workspace'),
  item('11-field-overview-390.png', 390, `/fields/${field}?season=${season}`, '东区一号田', '.field-page__workspace'),
  item('12-field-data-390.png', 390, `/fields/${field}?tab=data&season=${season}`, '田块数据', '.field-page__workspace'),
  item('13-results-center-1440.png', 1440, '/results', '可读成果', '.result-list'),
  item('14-result-detail-1440.png', 1440, `/results/${resultCultivation}`, '栽培方案', '.result-detail-page__panel'),
  item('15-task-detail-1440.png', 1440, `/tasks/${taskRgb}?${ctx}`, '当前状态', '.task-detail-overview'),
  item('16-spatial-truth-safe-1440.png', 1440, `/results/${resultRgb}`, 'RGB 追肥处方', '.result-detail-page__panel'),
  item('17-evidence-page-level-1440.png', 1440, `/results/${resultRgb}?tab=evidence`, '第 18 页', '.result-detail-page__panel'),
  item('18-result-detail-1024.png', 1024, `/results/${resultCultivation}`, '栽培方案', '.result-detail-page__panel'),
  item('19-result-detail-768.png', 768, `/results/${resultCultivation}`, '栽培方案', '.result-detail-page__panel'),
  item('20-results-center-390.png', 390, '/results', '可读成果', '.result-list'),
  item('21-result-detail-390.png', 390, `/results/${resultCultivation}`, '栽培方案', '.result-detail-page__panel'),
  item('22-task-detail-390.png', 390, `/tasks/${taskRgb}?${ctx}`, '当前状态', '.task-detail-overview'),
  item('23-tools-index-1440.png', 1440, '/expert', '专业工具', '.expert-index__rows'),
  item('24-rgb-user-range-1440.png', 1440, toolRoute('rgb', rgbAsset, '&dose=USER_RANGE&min=4&max=8'), '自定义范围', '.professional-tool', '', 'range'),
  item('25-m3m-blocked-1440.png', 1440, toolRoute('multispectral', m3mAsset), '需要确认波段信息', '.tool-header__readiness'),
  item('26-tool-context-rail-1920.png', 1920, toolRoute('rgb', rgbAsset), '无人机 RGB 追肥处方', '.professional-tool'),
  item('27-tool-detail-1024.png', 1024, toolRoute('rgb', rgbAsset), '无人机 RGB 追肥处方', '.professional-tool'),
  item('28-tool-detail-768.png', 768, toolRoute('rgb', rgbAsset), '无人机 RGB 追肥处方', '.professional-tool'),
  item('29-tools-index-390.png', 390, '/expert', '专业工具', '.expert-index__rows'),
  item('30-rgb-user-range-390.png', 390, toolRoute('rgb', rgbAsset, '&dose=USER_RANGE&min=4&max=8'), '自定义范围', '.professional-tool', '', 'range'),
  item('31-m3m-blocked-390.png', 390, toolRoute('multispectral', m3mAsset), '需要确认波段信息', '.tool-header__readiness'),
  item('32-knowledge-search-1440.png', 1440, '/knowledge?q=追肥', '搜索结果', '.knowledge-page'),
  item('33-source-detail-1440.png', 1440, '/knowledge', '来源详情', '.knowledge-page__reading'),
  item('34-evidence-page-level-knowledge-1440.png', 1440, '/knowledge?q=追肥', '页级依据可用', '.knowledge-page__reading'),
  item('35-evidence-source-level-1440.png', 1440, '/knowledge', '来源级资料', '.knowledge-page__reading'),
  item('36-admin-governance-1440.png', 1440, '/admin', '知识与来源', '.admin-governance'),
  item('37-knowledge-context-rail-1920.png', 1920, '/knowledge', '依据', '.knowledge-context-panel'),
  item('38-knowledge-1024.png', 1024, '/knowledge?q=追肥', '搜索结果', '.knowledge-page'),
  item('39-knowledge-768.png', 768, '/knowledge?q=追肥', '搜索结果', '.knowledge-page'),
  item('40-knowledge-390.png', 390, '/knowledge?q=追肥', '搜索结果', '.knowledge-page'),
  item('41-source-detail-390.png', 390, '/knowledge?q=追肥', '来源详情', '.knowledge-page__reading', '', 'open-reading'),
  item('42-admin-governance-390.png', 390, '/admin', '知识与来源', '.admin-governance'),
  item('43-admin-unauthorized-390.png', 390, '/admin', '无权访问此页面', '.app-empty-state', 'admin-unauthorized'),
  item('44-unauthorized-representative-1440.png', 1440, '/knowledge', '当前资料不可访问', '.knowledge-page', 'knowledge-unauthorized'),
  item('45-degraded-representative-1440.png', 1440, '/knowledge', '资料暂时不可用', '.knowledge-page', 'knowledge-degraded'),
  item('46-empty-representative-1440.png', 1440, '/knowledge?q=没有匹配结果', '没有找到匹配资料', '.knowledge-page', 'knowledge-empty'),
  item('47-error-representative-390.png', 390, `/assistant/c/visual-error-001?${ctx}`, '当前数据暂时无法读取', '.assistant-page'),
  item('48-long-metadata-representative-390.png', 390, '/knowledge', '盐城地区优质稻米生产全程技术手册', '.knowledge-page__reading', '', 'open-second-reading'),
]

let staleFrameScreenshotCount = 0
let expectedObjectVisualMismatchCount = 0
let horizontalOverflowCount = 0
let textClippingCount = 0
let contentOcclusionCount = 0
let unintendedFixedOverlapCount = 0
let missingCriticalLabelCount = 0
let touchTargetP1Count = 0
let keyboardBlockerCount = 0
let focusLossBlockerCount = 0
let rawHttpStatusVisibleCount = 0
let rawEnumExposureCount = 0
let rawFixtureIdVisibleCount = 0
let rawRouteStateCopyVisibleCount = 0
let rawContextIdVisibleCount = 0
let defaultScreenshotUnrelatedFocusCount = 0
const manifest = []

async function stable(page, selector) {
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

async function prepare(page, current) {
  if (current.setup === 'home') await page.waitForTimeout(100)
  if (current.route.includes('/expert/') && current.route !== '/expert') {
    const range = page.locator('select').filter({ has: page.locator('option[value="USER_RANGE"]') })
    if (current.route.includes('dose=USER_RANGE') && await range.count()) await range.first().selectOption('USER_RANGE')
  }
  if (current.setup === 'open-reading') await page.locator('.knowledge-page__list button').first().click()
  if (current.setup === 'open-second-reading') await page.locator('.knowledge-page__list button').nth(1).click()
}

function auditSnapshot(page, width) {
  return page.evaluate(viewportWidth => {
    const visible = node => { const rect = node.getBoundingClientRect(); const style = getComputedStyle(node); const closedDetails = node.closest('details:not([open])'); return rect.width > 1 && rect.height > 1 && style.visibility !== 'hidden' && style.display !== 'none' && (!closedDetails || node.matches('summary')) }
    const text = document.body.innerText
    const elements = [...document.querySelectorAll('body *')].filter(visible)
    const clippingCandidates = elements.filter(node => {
      const style = getComputedStyle(node)
      return style.textOverflow === 'ellipsis' && node.scrollWidth - node.clientWidth > 2 && node.innerText?.trim()
    }).map(node => ({ tag: node.tagName, className: String(node.className || ''), text: node.innerText.trim().slice(0, 120) }))
    const fixed = elements.filter(node => ['fixed', 'sticky'].includes(getComputedStyle(node).position)).map(node => ({ tag: node.tagName, rect: node.getBoundingClientRect(), z: Number(getComputedStyle(node).zIndex) || 0 }))
    const overlap = fixed.some((a, index) => fixed.slice(index + 1).some(b => a.z === b.z && a.rect.left < b.rect.right && a.rect.right > b.rect.left && a.rect.top < b.rect.bottom && a.rect.bottom > b.rect.top))
    const controls = [...document.querySelectorAll('button, a[href], input:not([type="hidden"]), select, textarea')].filter(visible)
    const missingLabels = controls.filter(node => {
      const nativeLabels = 'labels' in node && node.labels ? [...node.labels].map(label => label.innerText.trim()).filter(Boolean).join(' ') : ''
      const label = node.getAttribute('aria-label') || node.getAttribute('title') || ('innerText' in node ? node.innerText.trim() : '') || nativeLabels || (node.id && document.querySelector(`label[for="${CSS.escape(node.id)}"]`)?.textContent?.trim())
      return !label
    }).length
    const compactTargetCandidates = viewportWidth <= 390 ? controls.filter(node => { const rect = node.getBoundingClientRect(); return node.matches('button, a[href]') && (rect.width < 32 || rect.height < 32) }).map(node => { const rect = node.getBoundingClientRect(); return { tag: node.tagName, className: String(node.className || ''), label: node.getAttribute('aria-label') || node.innerText.trim(), width: Math.round(rect.width), height: Math.round(rect.height) } }) : []
    const rawHttp = (text.match(/\b(?:401|403|404|500|502|503)\b/g) || []).length
    const rawEnum = (text.match(/\b(?:AUTO|USER_RANGE|PAGE_LEVEL|SOURCE_LEVEL_ONLY|BAND_MAPPING_UNRESOLVED|SERVICE_UNAVAILABLE)\b/g) || []).length
    const rawFixture = (text.match(/\b(?:visual_fixture|test-only|fixture)\b/gi) || []).length
    const rawRoute = (text.match(/\b(?:origin=|returnTo|router state|context payload)\b/gi) || []).length
    const rawContext = (text.match(/\b(?:farm_visual_\d+|field_visual_\d+|season_visual_\d+|asset_visual_\w+|alg_result_\w+|alg_task_\w+)\b/gi) || []).length
    return { overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth, clipping: clippingCandidates.length, clippingCandidates, overlap, missingLabels, compactTargets: compactTargetCandidates.length, compactTargetCandidates, rawHttp, rawEnum, rawFixture, rawRoute, rawContext }
  }, width)
}

async function keyboardAudit(page) {
  const control = page.locator('a[href], button, input:not([type="hidden"]), select, textarea').filter({ visible: true }).first()
  if (!await control.count()) return { keyboardBlocker: 0, focusLoss: 0 }
  await control.focus()
  const initial = await page.evaluate(() => document.activeElement instanceof HTMLElement && document.activeElement !== document.body)
  await page.keyboard.press('Tab')
  const afterTab = await page.evaluate(() => document.activeElement instanceof HTMLElement && document.activeElement !== document.body)
  return { keyboardBlocker: initial && afterTab ? 0 : 1, focusLoss: initial ? 0 : 1 }
}

async function prepareDefaultFocus(page) {
  await page.evaluate(() => {
    const active = document.activeElement
    if (active instanceof HTMLElement && active !== document.body) active.blur()
    document.body.focus({ preventScroll: true })
  })
  await page.waitForFunction(() => document.activeElement === document.body)
  return page.evaluate(() => ({
    tag: document.activeElement?.tagName || '',
    ariaLabel: document.activeElement?.getAttribute('aria-label') || '',
    href: document.activeElement?.getAttribute('href') || '',
  }))
}

async function capture(current) {
  const context = await browser.newContext({ viewport: { width: current.width, height: current.height }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []; const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(String(error)))
  try {
    const url = `${base}?route=${encodeURIComponent(current.route)}${current.fixtureState ? `&fixtureState=${encodeURIComponent(current.fixtureState)}` : ''}${current.setup === 'home' ? '&home=1' : ''}`
    let navigationError = null
    for (let attempt = 0; attempt < 3; attempt += 1) {
      try { await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 }); navigationError = null; break }
      catch (error) { navigationError = error; await page.waitForTimeout(350 * (attempt + 1)) }
    }
    if (navigationError) throw navigationError
    await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 })
    const initialSelector = current.setup.startsWith('open-') ? '.knowledge-page' : current.selector
    await page.locator(initialSelector).first().waitFor({ state: 'visible', timeout: 20000 })
    await prepare(page, current)
    await page.locator(current.selector).first().waitFor({ state: 'visible', timeout: 20000 })
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.waitForFunction(() => document.fonts.status === 'loaded')
    await page.evaluate(() => document.fonts.ready)
    if (await page.locator('.app-skeleton:visible').count()) throw new Error('Loading skeleton remained visible at capture boundary')
    const expected = page.getByText(current.expected, { exact: false }).filter({ visible: true }).first()
    await expected.waitFor({ state: 'visible', timeout: 15000 })
    if (current.setup === 'range') await expected.scrollIntoViewIfNeeded()
    await stable(page, current.selector)
    const before = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (before.state !== 'ready') throw new Error(`Capture precondition failed: ${JSON.stringify(before)}`)
    const box = await expected.boundingBox()
    const inViewport = Boolean(box && box.width > 2 && box.height > 2 && box.x + box.width > 0 && box.x < current.width && box.y + box.height > 0 && box.y < current.height)
    if (!inViewport) { expectedObjectVisualMismatchCount += 1; throw new Error(`Expected object outside viewport: ${current.expected}`) }
    const focusedElement = await prepareDefaultFocus(page)
    if (focusedElement.tag !== 'BODY') {
      defaultScreenshotUnrelatedFocusCount += 1
      throw new Error(`Default screenshot retained unrelated focus: ${JSON.stringify(focusedElement)}`)
    }
    const audit = await auditSnapshot(page, current.width)
    horizontalOverflowCount += Number(audit.overflow); textClippingCount += audit.clipping; contentOcclusionCount += Number(audit.overlap); unintendedFixedOverlapCount += Number(audit.overlap)
    missingCriticalLabelCount += audit.missingLabels; touchTargetP1Count += audit.compactTargets; keyboardBlockerCount += keyboard.keyboardBlocker; focusLossBlockerCount += keyboard.focusLoss
    rawHttpStatusVisibleCount += audit.rawHttp; rawEnumExposureCount += audit.rawEnum; rawFixtureIdVisibleCount += audit.rawFixture; rawRouteStateCopyVisibleCount += audit.rawRoute; rawContextIdVisibleCount += audit.rawContext
    const pixels = await page.screenshot({ path: resolve(outputDir, current.file), animations: 'disabled' })
    const pixelProof = await expected.screenshot()
    const keyboard = await keyboardAudit(page)
    const after = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (after.routeName !== before.routeName || after.state !== 'ready' || !(await expected.isVisible())) { staleFrameScreenshotCount += 1; throw new Error('DOM/pixel parity sanity check failed') }
    manifest.push({ file: current.file, viewport: { width: current.width, height: current.height }, route: current.route, state: current.fixtureState || 'ready', fixtureSource: 'tests/fixtures/final-ui-visual-fixture-harness.ts + final-ui-visual-fixture-backend.mjs (TEST ONLY)', scrollState: current.setup === 'range' ? 'parameters' : 'top/default', focusState: 'DEFAULT', focusedElement, expectedVisibleObject: current.expected, expectedSelector: current.selector, expectedVisibleInViewport: inViewport, consoleErrors, pageErrors, horizontalOverflow: audit.overflow, textClippingCount: audit.clipping, textClippingCandidates: audit.clippingCandidates, contentOcclusion: audit.overlap, missingCriticalLabelCount: audit.missingLabels, touchTargetP1Count: audit.compactTargets, touchTargetCandidates: audit.compactTargetCandidates, screenshotSha256: createHash('sha256').update(pixels).digest('hex'), pixelProofSha256: createHash('sha256').update(pixelProof).digest('hex') })
  } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try { for (const current of matrix) await capture(current) } finally { await browser.close() }

const boardMembers = [
  ['Assistant', '01-assistant-homepage-1440.png'], ['Field', '06-field-overview-1440.png'], ['Result', '14-result-detail-1440.png'], ['Tool', '24-rgb-user-range-1440.png'], ['Knowledge', '33-source-detail-1440.png'], ['Admin', '36-admin-governance-1440.png'],
]
async function board(name, filter = '') {
  const images = await Promise.all(boardMembers.map(async ([label, file]) => ({ label, image: `data:image/png;base64,${(await readFile(resolve(outputDir, file))).toString('base64')}` })))
  const html = `<!doctype html><meta charset="utf-8"><style>body{margin:0;padding:28px;background:#f4f7f6;color:#17211f;font:16px system-ui}h1{margin:0 0 18px;font-size:22px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}figure{margin:0;background:#fff;border:1px solid #dce5e2;padding:10px}figcaption{font-weight:700;margin-bottom:8px}img{display:block;width:100%;height:auto;${filter}}</style><h1>${name}</h1><main class="grid">${images.map(({ label, image }) => `<figure><figcaption>${label}</figcaption><img src="${image}"></figure>`).join('')}</main>`
  const htmlPath = resolve(boardDir, `${name}.html`)
  await writeFile(htmlPath, html)
  const boardBrowser = await chromium.launch({ headless: true })
  const page = await boardBrowser.newPage({ viewport: { width: 1800, height: 1100 }, deviceScaleFactor: 1 })
  await page.goto(pathToFileURL(htmlPath).href, { waitUntil: 'load' })
  const pixels = await page.screenshot({ path: resolve(boardDir, `${name}.png`), fullPage: true })
  await boardBrowser.close()
  return createHash('sha256').update(pixels).digest('hex')
}
const thumbnailBoardSha256 = await board('P8_THUMBNAIL_STRUCTURE_BOARD')
const blurBoardSha256 = await board('P8_BLUR_HIERARCHY_BOARD', 'filter:blur(7px)')
const domPixelParity = manifest.length === matrix.length && staleFrameScreenshotCount === 0 && expectedObjectVisualMismatchCount === 0 ? 'PASS' : 'FAIL'
await writeFile(resolve(root, 'SCREENSHOT_MANIFEST.json'), JSON.stringify({ generatedAt: new Date().toISOString(), screenshotCount: manifest.length, staleFrameScreenshotCount, expectedObjectVisualMismatchCount, domPixelParity, horizontalOverflowCount, textClippingCount, contentOcclusionCount, unintendedFixedOverlapCount, missingCriticalLabelCount, touchTargetP1Count, keyboardBlockerCount, focusLossBlockerCount, defaultScreenshotUnrelatedFocusCount, rawHttpStatusVisibleCount, rawEnumExposureCount, rawFixtureIdVisibleCount, rawRouteStateCopyVisibleCount, rawContextIdVisibleCount, thumbnailBoardSha256, blurBoardSha256, screenshots: manifest }, null, 2))
console.log(`P8_SCREENSHOT_COUNT=${manifest.length}`)
console.log(`VISUAL_CAPTURE_DOM_PIXEL_PARITY=${domPixelParity}`)
console.log(`STALE_FRAME_SCREENSHOT_COUNT=${staleFrameScreenshotCount}`)
console.log(`SCREENSHOT_EXPECTED_OBJECT_VISUAL_MISMATCH_COUNT=${expectedObjectVisualMismatchCount}`)
console.log(`HORIZONTAL_OVERFLOW_COUNT=${horizontalOverflowCount}`)
console.log(`TEXT_CLIPPING_COUNT=${textClippingCount}`)
console.log(`CONTENT_OCCLUSION_COUNT=${contentOcclusionCount}`)
console.log(`MISSING_CRITICAL_LABEL_COUNT=${missingCriticalLabelCount}`)
console.log(`TOUCH_TARGET_P1_COUNT=${touchTargetP1Count}`)
