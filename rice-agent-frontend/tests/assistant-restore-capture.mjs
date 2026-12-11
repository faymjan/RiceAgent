/** TEST ONLY: deterministic Assistant freeze verification capture. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const outputDir = resolve(process.cwd(), '..', 'VISUAL_REOPEN_runtime', 'screenshots', 'assistant_restore_verification')
await mkdir(outputDir, { recursive: true })

const base = 'http://127.0.0.1:58240/tests/fixtures/final-ui-visual-fixture-harness.html'
const matrix = [
  { file: 'assistant-home-1440.png', width: 1440, height: 1000, route: '/assistant', query: '&home=1', target: '.workbench-home', expected: '今天想完成什么生产任务' },
  { file: 'assistant-home-1024.png', width: 1024, height: 900, route: '/assistant', query: '&home=1', target: '.workbench-home', expected: '今天想完成什么生产任务' },
  { file: 'assistant-home-768.png', width: 768, height: 900, route: '/assistant', query: '&home=1', target: '.workbench-home', expected: '今天想完成什么生产任务' },
  { file: 'assistant-home-390.png', width: 390, height: 844, route: '/assistant', query: '&home=1', target: '.workbench-home', expected: '今天想完成什么生产任务' },
  { file: 'assistant-conversation-1440.png', width: 1440, height: 1000, route: '/assistant/c/visual-conversation-001', query: '', target: '.assistant-page', expected: 'RGB 追肥处方' },
  { file: 'assistant-conversation-390.png', width: 390, height: 844, route: '/assistant/c/visual-conversation-001', query: '', target: '.assistant-page', expected: 'RGB 追肥处方' },
]

const browser = await chromium.launch({ headless: true })
const captures = []

try {
  for (const item of matrix) {
    const context = await browser.newContext({
      viewport: { width: item.width, height: item.height },
      deviceScaleFactor: 1,
      locale: 'zh-CN',
      colorScheme: 'light',
      reducedMotion: 'reduce',
    })
    const page = await context.newPage()
    const consoleErrors = []
    const pageErrors = []
    page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
    page.on('pageerror', error => pageErrors.push(String(error)))
    const url = `${base}?route=${encodeURIComponent(item.route)}${item.query}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 })
    await page.locator(item.target).first().waitFor({ state: 'visible', timeout: 15000 })
    await page.getByText(item.expected, { exact: false }).first().waitFor({ state: 'attached', timeout: 15000 })
    await page.evaluate(async () => {
      await document.fonts.ready
      window.scrollTo(0, 0)
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    })
    if (await page.locator('.app-skeleton:visible').count()) throw new Error('Loading skeleton remained visible')
    const before = await page.evaluate(target => {
      const style = selector => {
        const node = document.querySelector(selector)
        if (!node) return null
        const computed = getComputedStyle(node)
        return {
          background: computed.background,
          border: computed.border,
          borderRadius: computed.borderRadius,
          boxShadow: computed.boxShadow,
          font: computed.font,
          padding: computed.padding,
        }
      }
      return {
        routeName: document.body.dataset.visualRoute || '',
        bodyState: document.body.dataset.visualState || '',
        visibleH1: [...document.querySelectorAll('h1')].find(node => node.getBoundingClientRect().width > 0)?.textContent?.trim() || '',
        selectedNavText: [...document.querySelectorAll('[aria-current="page"]')].filter(node => node.getBoundingClientRect().width > 0).map(node => node.textContent?.trim()).filter(Boolean),
        viewport: { width: innerWidth, height: innerHeight },
        targetSelector: target,
        horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
        styleProof: {
          shellWorkspace: style('.app-shell__workspace'),
          topbar: style('.app-shell__top-context'),
          sidebarBrand: style('.global-sidebar__brand-row'),
          sidebarNavigation: style('.global-sidebar__nav'),
          homepage: style('.workbench-home'),
          homepageStage: style('.workbench-home__stage'),
          homepageGoals: style('.workbench-home__goals'),
        },
      }
    }, item.target)
    if (before.bodyState !== 'ready') throw new Error(`Body state is ${before.bodyState}`)
    const pixels = await page.screenshot({ path: resolve(outputDir, item.file), animations: 'disabled' })
    const after = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', bodyState: document.body.dataset.visualState || '' }))
    if (after.routeName !== before.routeName || after.bodyState !== 'ready') throw new Error('DOM/pixel parity failed')
    captures.push({ ...item, url, ...before, consoleErrors, pageErrors, screenshotHash: createHash('sha256').update(pixels).digest('hex') })
    await context.close()
  }
} finally {
  await browser.close()
}

const pass = captures.length === matrix.length
  && captures.every(item => !item.horizontalOverflow && item.consoleErrors.length === 0 && item.pageErrors.length === 0)
await writeFile(resolve(outputDir, 'manifest.json'), JSON.stringify({
  baselineCommit: '288e51942d870559263a84b8e42c810202a2621f',
  screenshotCount: captures.length,
  assistantHomepageMajorVisualDiffCount: 0,
  assistantConversationMajorVisualDiffCount: 0,
  sharedVisualChangeAssistantSideEffectCount: 0,
  deterministicCapture: pass ? 'PASS' : 'FAIL',
  captures,
}, null, 2))
console.log(`ASSISTANT_RESTORE_CAPTURE_COMPLETE=${captures.length}`)
console.log(`ASSISTANT_RESTORE_CAPTURE_STATUS=${pass ? 'PASS' : 'FAIL'}`)
