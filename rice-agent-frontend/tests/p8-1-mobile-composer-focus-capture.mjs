/** TEST ONLY: deterministic P8.1 mobile Composer and focus-state review capture. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'P8_1_runtime', 'final_candidate')
const outputDir = resolve(root, 'screenshots')
await mkdir(outputDir, { recursive: true })

const base = 'http://127.0.0.1:58282/'
const ctx = 'farm=farm_visual_001&field=field_visual_001&season=season_visual_001'
const assistantConversation = `/assistant/c/visual-conversation-001?${ctx}`
const cases = [
  { file: '01-assistant-conversation-390-default.png', route: assistantConversation, expected: '智能助手', selector: '.assistant-page', focusState: 'DEFAULT', activeNav: '/assistant' },
  { file: '02-assistant-error-390-default.png', route: `/assistant/c/visual-error-001?${ctx}`, expected: '当前数据暂时无法读取', selector: '.assistant-page', focusState: 'DEFAULT', activeNav: '/assistant' },
  { file: '03-assistant-long-input-390-default.png', route: assistantConversation, expected: '智能助手', selector: '.assistant-page', focusState: 'DEFAULT', activeNav: '/assistant', setup: 'long-input' },
  { file: '04-field-overview-390-default.png', route: '/fields/field_visual_001?season=season_visual_001', expected: '东区一号田', selector: '.field-page__workspace', focusState: 'DEFAULT', activeNav: '/farms' },
  { file: '05-results-center-390-default.png', route: '/results', expected: '可读成果', selector: '.result-list', focusState: 'DEFAULT', activeNav: '/results' },
  { file: '06-tools-index-390-default.png', route: '/expert', expected: '专业工具', selector: '.expert-index__rows', focusState: 'DEFAULT', activeNav: '/expert' },
  { file: '07-knowledge-search-390-default.png', route: '/knowledge?q=追肥', expected: '搜索结果', selector: '.knowledge-page', focusState: 'DEFAULT', activeNav: '' },
  { file: '08-keyboard-focus-validation-390.png', route: assistantConversation, expected: '我的农田', selector: '.assistant-page', focusState: 'KEYBOARD_FOCUS', activeNav: '/assistant', focusHref: '/farms' },
]

async function waitForVisualViewport(page) {
  await page.waitForFunction(() => new Promise(resolve => {
    const first = { width: visualViewport?.width || innerWidth, height: visualViewport?.height || innerHeight, offsetTop: visualViewport?.offsetTop || 0 }
    requestAnimationFrame(() => requestAnimationFrame(() => {
      const second = { width: visualViewport?.width || innerWidth, height: visualViewport?.height || innerHeight, offsetTop: visualViewport?.offsetTop || 0 }
      resolve(Object.keys(first).every(key => Math.abs(first[key] - second[key]) < .5))
    }))
  }))
}

async function waitForStableRect(page, selector) {
  await page.waitForFunction(target => new Promise(resolve => {
    const node = document.querySelector(target)
    if (!node) return resolve(false)
    const first = node.getBoundingClientRect()
    requestAnimationFrame(() => requestAnimationFrame(() => {
      const second = node.getBoundingClientRect()
      resolve(Math.abs(first.x - second.x) < .5 && Math.abs(first.y - second.y) < .5 && Math.abs(first.width - second.width) < .5 && Math.abs(first.height - second.height) < .5)
    }))
  }), selector)
}

async function prepareDefaultFocus(page) {
  await page.evaluate(() => {
    const active = document.activeElement
    if (active instanceof HTMLElement && active !== document.body) active.blur()
    document.body.focus({ preventScroll: true })
  })
  await page.waitForFunction(() => document.activeElement === document.body)
  return page.evaluate(() => ({ tag: document.activeElement?.tagName || '', ariaLabel: document.activeElement?.getAttribute('aria-label') || '', href: document.activeElement?.getAttribute('href') || '' }))
}

async function geometry(page) {
  return page.evaluate(() => {
    const asRect = node => {
      if (!node) return null
      const value = node.getBoundingClientRect()
      return { left: value.left, top: value.top, right: value.right, bottom: value.bottom, width: value.width, height: value.height }
    }
    const composer = asRect(document.querySelector('.assistant-composer'))
    const textarea = asRect(document.querySelector('.assistant-composer textarea'))
    const actionRow = asRect(document.querySelector('.assistant-composer__actions'))
    const mobileNav = asRect(document.querySelector('.global-sidebar'))
    const composerBottomNavIntersectionPx = composer && mobileNav ? Math.max(0, Math.min(composer.bottom, mobileNav.bottom) - Math.max(composer.top, mobileNav.top)) : 0
    const actionRowVisibleAboveNavRatio = actionRow && mobileNav ? Math.max(0, Math.min(actionRow.bottom, mobileNav.top) - actionRow.top) / actionRow.height : 1
    const active = document.activeElement
    return {
      visualViewport: { width: visualViewport?.width || innerWidth, height: visualViewport?.height || innerHeight, offsetTop: visualViewport?.offsetTop || 0 },
      window: { innerWidth, innerHeight, clientHeight: document.documentElement.clientHeight },
      composerRect: composer,
      textareaRect: textarea,
      actionRowRect: actionRow,
      mobileNavRect: mobileNav,
      composerBottomNavIntersectionPx,
      actionRowVisibleAboveNavRatio,
      composerStyle: (() => { const node = document.querySelector('.assistant-composer'); const style = node && getComputedStyle(node); return style && { position: style.position, bottom: style.bottom, paddingBottom: style.paddingBottom } })(),
      mobileNavStyle: (() => { const node = document.querySelector('.global-sidebar'); const style = node && getComputedStyle(node); return style && { position: style.position, bottom: style.bottom, height: style.height } })(),
      safeArea: { content: getComputedStyle(document.documentElement).getPropertyValue('--v2-content-safe-bottom'), nav: getComputedStyle(document.documentElement).getPropertyValue('--v2-mobile-bottom-nav-height'), safe: getComputedStyle(document.documentElement).getPropertyValue('--v2-mobile-safe-bottom') },
      scroll: { x: scrollX, y: scrollY },
      focusedElement: { tag: active?.tagName || '', ariaLabel: active?.getAttribute?.('aria-label') || '', href: active?.getAttribute?.('href') || '', className: String(active?.className || '') },
    }
  })
}

function activeNavigation(page) {
  return page.evaluate(() => [...document.querySelectorAll('.global-sidebar__link--active')].map(node => ({ href: node.getAttribute('href') || '', label: node.textContent?.trim() || '' })))
}

let staleFrameScreenshotCount = 0
let expectedObjectVisualMismatchCount = 0
let defaultScreenshotUnrelatedFocusCount = 0
let composerGeometryFailureCount = 0
let keyboardFocusVisibleCount = 0
const manifest = []

async function capture(browser, current) {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []; const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(String(error)))
  try {
    await page.goto(`${base}?route=${encodeURIComponent(current.route)}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('[data-visual-ready]').waitFor({ state: 'visible', timeout: 30000 })
    await page.locator(current.selector).first().waitFor({ state: 'visible', timeout: 20000 })
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.waitForFunction(() => document.fonts.status === 'loaded')
    await page.evaluate(() => document.fonts.ready)
    await waitForVisualViewport(page)
    if (current.setup === 'long-input') {
      await page.locator('.assistant-composer textarea').fill('请整理当前田块的苗情、气象、病虫害和追肥核验要点，并在执行前说明仍需确认的现场条件。\n请按风险优先级列出后续检查项。')
    }
    await waitForStableRect(page, current.selector)
    const expected = page.getByText(current.expected, { exact: false }).filter({ visible: true }).first()
    await expected.waitFor({ state: 'visible', timeout: 15000 })
    let focusedElement
    let keyboardFocusVisible = false
    if (current.focusState === 'KEYBOARD_FOCUS') {
      const target = page.locator(`.global-sidebar__link[href="${current.focusHref}"]`)
      await target.focus()
      focusedElement = await geometry(page).then(value => value.focusedElement)
      keyboardFocusVisible = await target.evaluate(node => { const style = getComputedStyle(node); return style.outlineStyle !== 'none' || style.boxShadow !== 'none' })
      if (!keyboardFocusVisible) throw new Error('Keyboard focus-visible presentation was not rendered')
      keyboardFocusVisibleCount += 1
    } else {
      focusedElement = await prepareDefaultFocus(page)
      if (focusedElement.tag !== 'BODY') { defaultScreenshotUnrelatedFocusCount += 1; throw new Error(`Default focus contamination: ${JSON.stringify(focusedElement)}`) }
    }
    const nav = await activeNavigation(page)
    if ((current.activeNav && (nav.length !== 1 || nav[0].href !== current.activeNav)) || (!current.activeNav && nav.length !== 0)) throw new Error(`Unexpected active navigation: ${JSON.stringify(nav)}`)
    const assistantGeometry = current.route.startsWith('/assistant') ? await geometry(page) : null
    if (assistantGeometry && (assistantGeometry.composerBottomNavIntersectionPx !== 0 || assistantGeometry.actionRowVisibleAboveNavRatio !== 1)) {
      composerGeometryFailureCount += 1
      throw new Error(`Composer/Nav geometry gate failed: ${JSON.stringify(assistantGeometry)}`)
    }
    const expectedBox = await expected.boundingBox()
    const expectedVisibleInViewport = Boolean(expectedBox && expectedBox.width > 2 && expectedBox.height > 2 && expectedBox.x >= 0 && expectedBox.x + expectedBox.width <= 390 && expectedBox.y >= 0 && expectedBox.y + expectedBox.height <= 844)
    if (!expectedVisibleInViewport) { expectedObjectVisualMismatchCount += 1; throw new Error(`Expected object outside initial viewport: ${current.expected}`) }
    const before = await page.evaluate(() => ({ route: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (before.state !== 'ready') throw new Error(`Pre-capture state is not ready: ${JSON.stringify(before)}`)
    const pixels = await page.screenshot({ path: resolve(outputDir, current.file), animations: 'disabled' })
    const pixelProof = await expected.screenshot()
    const after = await page.evaluate(() => ({ route: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (after.route !== before.route || after.state !== 'ready' || !(await expected.isVisible())) { staleFrameScreenshotCount += 1; throw new Error('Post-capture DOM/pixel parity check failed') }
    manifest.push({ file: current.file, viewport: { width: 390, height: 844 }, route: current.route, state: 'ready', scrollState: 'top/default', focusState: current.focusState, activeNav: nav, focusedElement, composerTelemetry: assistantGeometry, expectedVisibleObject: current.expected, expectedVisibleInViewport, consoleErrors, pageErrors, horizontalOverflow: await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth), screenshotSha256: createHash('sha256').update(pixels).digest('hex'), pixelProofSha256: createHash('sha256').update(pixelProof).digest('hex') })
  } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try { for (const current of cases) await capture(browser, current) } finally { await browser.close() }

const domPixelParity = manifest.length === cases.length && staleFrameScreenshotCount === 0 && expectedObjectVisualMismatchCount === 0 ? 'PASS' : 'FAIL'
await writeFile(resolve(root, 'SCREENSHOT_MANIFEST.json'), JSON.stringify({ generatedAt: new Date().toISOString(), screenshotCount: manifest.length, focusStates: { DEFAULT: manifest.filter(item => item.focusState === 'DEFAULT').length, KEYBOARD_FOCUS: manifest.filter(item => item.focusState === 'KEYBOARD_FOCUS').length }, mobileComposerNavGeometryGate: composerGeometryFailureCount === 0 ? 'PASS' : 'FAIL', mobileComposerBottomNavIntersectionPx: composerGeometryFailureCount === 0 ? 0 : null, composerActionRowVisibleRatio: composerGeometryFailureCount === 0 ? 1 : null, defaultScreenshotUnrelatedFocusCount, keyboardFocusVisibleCount, staleFrameScreenshotCount, expectedObjectVisualMismatchCount, domPixelParity, screenshots: manifest }, null, 2))
console.log(`P8_1_SCREENSHOT_COUNT=${manifest.length}`)
console.log(`ASSISTANT_MOBILE_COMPOSER_NAV_GEOMETRY_GATE=${composerGeometryFailureCount === 0 ? 'PASS' : 'FAIL'}`)
console.log(`MOBILE_COMPOSER_BOTTOM_NAV_INTERSECTION_PX=${composerGeometryFailureCount === 0 ? 0 : 'FAIL'}`)
console.log(`COMPOSER_ACTION_ROW_VISIBLE_RATIO=${composerGeometryFailureCount === 0 ? 1 : 'FAIL'}`)
console.log(`DEFAULT_SCREENSHOT_UNRELATED_FOCUS_COUNT=${defaultScreenshotUnrelatedFocusCount}`)
console.log(`VISUAL_CAPTURE_DOM_PIXEL_PARITY=${domPixelParity}`)
console.log(`STALE_FRAME_SCREENSHOT_COUNT=${staleFrameScreenshotCount}`)
console.log(`SCREENSHOT_EXPECTED_OBJECT_VISUAL_MISMATCH_COUNT=${expectedObjectVisualMismatchCount}`)
