import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'
import { chromium } from 'playwright'

const frontendOrigin = 'http://127.0.0.1:58210'
const backendOrigin = 'http://127.0.0.1:58291'
const outputRoot = process.env.FINAL_UI_RUNTIME_OUTPUT_ROOT
  ? path.resolve(process.env.FINAL_UI_RUNTIME_OUTPUT_ROOT)
  : path.resolve('..', 'P9_runtime', 'browser')
const screenshotRoot = path.join(outputRoot, 'screenshots')
const manifestPath = path.join(outputRoot, 'P9_BROWSER_RUNTIME_MANIFEST.json')
const runtimePath = path.join(outputRoot, 'P9_BROWSER_RUNTIME_STATUS.txt')
const processes = []

const scenarios = [
  { id: 'assistant-home', route: '/assistant', selector: '.assistant-page', expected: '今天想完成什么生产任务？', width: 1440, screenshot: true },
  { id: 'conversation', route: '/assistant/c/p9-final-conversation', selector: '.conversation-thread', expected: '最终工程验证对话', width: 1440 },
  { id: 'farms', route: '/farms', selector: '.farms-page', expected: '我的农田', width: 1440 },
  { id: 'field', route: '/fields/field_visual_001', selector: '.field-page', expected: '东区一号田', width: 1440 },
  { id: 'results', route: '/results', selector: '#primary-workspace', expected: '可读成果', width: 1440 },
  { id: 'result-detail', route: '/results/alg_result_rgb001', selector: '#primary-workspace', expected: '成果详情', width: 1440 },
  { id: 'task-detail', route: '/tasks/alg_task_rgb001', selector: '.task-detail-overview', expected: '执行生命周期', width: 1440 },
  { id: 'tools', route: '/expert', selector: '.expert-index', expected: '选择一个明确的专业工作流', width: 1440 },
  { id: 'cultivation-tool', route: '/expert/cultivation', selector: '.professional-tool', expected: '栽培方案', width: 1440 },
  { id: 'phenology-tool', route: '/expert/phenology', selector: '.professional-tool', expected: '生育期预测', width: 1440 },
  { id: 'rgb-tool', route: '/expert/rgb', selector: '.professional-tool', expected: '无人机 RGB 追肥处方', width: 1440 },
  { id: 'm3m-blocked', route: '/expert/multispectral?farm=farm_visual_001&field=field_visual_001&season=season_visual_001&asset=asset_visual_m3m001', selector: '.professional-tool', expected: '需要确认波段信息', width: 390, screenshot: true, scrollExpected: true },
  { id: 'satellite-tool', route: '/expert/satellite', selector: '.professional-tool', expected: '卫星追肥处方', width: 1440 },
  { id: 'knowledge', route: '/knowledge', selector: '.knowledge-page', expected: '搜索组织知识', width: 1440 },
  { id: 'source-detail', route: '/knowledge', selector: '.knowledge-page', expected: '来源详情', width: 1440, action: 'open-source', screenshot: true },
  { id: 'admin-authorized', route: '/admin', selector: '.admin-governance', expected: '知识与来源', width: 1440, screenshot: true },
  { id: 'admin-unauthorized', route: '/admin', selector: '.access-denied', expected: '暂无访问权限', width: 390, fixtureState: 'admin-unauthorized', screenshot: true },
  { id: 'cross-module-handoff', route: '/expert/rgb?origin=field&returnField=field_visual_001&returnTab=data&farm=farm_visual_001&field=field_visual_001&season=season_visual_001&asset=asset_visual_rgb001', selector: '.professional-tool', expected: '返回田块数据', width: 1440 },
  { id: 'mobile-390', route: '/assistant', selector: '.assistant-page', expected: '今天想完成什么生产任务？', width: 390, screenshot: true },
  { id: 'tablet-1024', route: '/results', selector: '#primary-workspace', expected: '可读成果', width: 1024 },
  { id: 'context-rail-1920', route: '/results/alg_result_rgb001', selector: '.analysis-context-panel', expected: '当前上下文', width: 1920, screenshot: true },
]

function launch(command, args, label, environment = {}) {
  const child = spawn(command, args, { cwd: process.cwd(), env: { ...process.env, ...environment }, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true })
  child.stdout.setEncoding('utf8')
  child.stderr.setEncoding('utf8')
  let stdout = ''
  let stderr = ''
  child.stdout.on('data', chunk => { stdout += chunk })
  child.stderr.on('data', chunk => { stderr += chunk })
  processes.push({ child, label, logs: () => ({ stdout, stderr }) })
  return child
}

async function waitFor(url, timeoutMs = 30000) {
  const deadline = Date.now() + timeoutMs
  let last = ''
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url)
      if (response.ok) return
      last = `${response.status} ${response.statusText}`
    } catch (error) { last = error instanceof Error ? error.message : String(error) }
    await new Promise(resolve => setTimeout(resolve, 250))
  }
  throw new Error(`Timed out waiting for ${url}: ${last}`)
}

function hash(buffer) { return createHash('sha256').update(buffer).digest('hex') }
async function visibleTextLocator(page, text, timeoutMs = 10000) {
  const deadline = Date.now() + timeoutMs
  const matches = page.getByText(text, { exact: false })
  while (Date.now() < deadline) {
    const count = await matches.count()
    for (let index = 0; index < count; index += 1) {
      const candidate = matches.nth(index)
      if (await candidate.isVisible()) return candidate
    }
    await page.waitForTimeout(100)
  }
  throw new Error(`Expected visible text not found: ${text}`)
}
async function twoFrameStable(page) {
  const sample = () => page.evaluate(() => ({ width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight, body: document.body.getBoundingClientRect().toJSON() }))
  let previous = await sample()
  for (let attempt = 0; attempt < 30; attempt += 1) {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
    const current = await sample()
    if (JSON.stringify(previous) === JSON.stringify(current)) return
    previous = current
  }
  throw new Error(`Layout did not stabilize: ${JSON.stringify(previous)}`)
}

async function seedConversation(page) {
  await page.addInitScript(() => {
    const scope = 'visual_fixture_user:visual_fixture_org'
    const sessions = [{
      id: 'p9-final-conversation',
      title: '最终工程验证对话',
      createdAt: '2026-08-29T08:00:00.000Z',
      updatedAt: '2026-08-29T08:01:00.000Z',
      messages: [
        { id: 'p9-user', role: 'user', content: '请进行最终工程验证。', createdAt: '16:00' },
        { id: 'p9-assistant', role: 'assistant', content: '最终工程验证对话已进入真实产品运行时。', createdAt: '16:01', generationStatus: 'done' },
      ],
    }]
    localStorage.setItem(`rice_agent_chat_sessions_v2:${scope}`, JSON.stringify(sessions))
    localStorage.setItem(`rice_agent_current_session_id_v2:${scope}`, 'p9-final-conversation')
    localStorage.setItem(`rice_chat_project_folders_v2:${scope}`, '[]')
    localStorage.setItem(`rice_chat_project_folder_assignments_v2:${scope}`, '{}')
  })
}

async function run() {
  await mkdir(screenshotRoot, { recursive: true })
  const buildIndex = await readFile(path.resolve('dist', 'index.html'), 'utf8')
  if (!buildIndex.includes('/assets/')) throw new Error('Production dist/index.html is missing bundled assets')

  launch(process.execPath, ['tests/fixtures/final-ui-visual-fixture-backend.mjs'], 'fixture-backend', { FINAL_UI_FIXTURE_PORT: '58291' })
  await waitFor(`${backendOrigin}/__fixture/health`)
  launch(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--host', '127.0.0.1', '--port', '58210', '--strictPort'], 'production-preview')
  await waitFor(frontendOrigin)

  const browser = await chromium.launch({ headless: true })
  const manifest = []
  let consoleErrorCount = 0
  let pageErrorCount = 0
  let staleFrameCount = 0
  let expectedObjectMismatchCount = 0
  let keyboardBlockerCount = 0
  let focusLossBlockerCount = 0
  let missingCriticalLabelCount = 0
  let touchTargetP1Count = 0

  try {
    for (const scenario of scenarios) {
      const height = scenario.width <= 390 ? 844 : 900
      const context = await browser.newContext({
        viewport: { width: scenario.width, height },
        reducedMotion: 'reduce',
        extraHTTPHeaders: scenario.fixtureState ? { 'x-rice-visual-state': scenario.fixtureState } : {},
      })
      const page = await context.newPage()
      await seedConversation(page)
      const consoleErrors = []
      const pageErrors = []
      const responseFailures = []
      page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
      page.on('pageerror', error => pageErrors.push(error.message))
      page.on('response', response => { if (response.status() >= 500) responseFailures.push(`${response.status()} ${response.url()}`) })

      await page.goto(`${frontendOrigin}${scenario.route}`, { waitUntil: 'domcontentloaded' })
      const target = page.locator(scenario.selector).first()
      await target.waitFor({ state: 'visible', timeout: 20000 })
      await page.evaluate(() => document.fonts.ready)
      if (scenario.action === 'open-source') {
        const sourceButton = page.locator('.knowledge-page__list button').first()
        await sourceButton.waitFor({ state: 'visible' })
        await sourceButton.click()
        await page.locator('.knowledge-page__reading').waitFor({ state: 'visible' })
      }
      await twoFrameStable(page)

      const expected = await visibleTextLocator(page, scenario.expected)
      if (scenario.scrollExpected) await expected.scrollIntoViewIfNeeded()
      const expectedBox = await expected.boundingBox()
      const expectedVisibleInViewport = Boolean(expectedBox && expectedBox.x < scenario.width && expectedBox.y < height && expectedBox.x + expectedBox.width > 0 && expectedBox.y + expectedBox.height > 0)
      if (!expectedVisibleInViewport) expectedObjectMismatchCount += 1
      const routeSanity = await page.evaluate(() => ({ pathname: location.pathname, search: location.search, skeletonCount: document.querySelectorAll('.app-skeleton').length, overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 }))
      if (routeSanity.pathname !== scenario.route.split('?')[0] || routeSanity.skeletonCount) staleFrameCount += 1

      await page.keyboard.press('Tab')
      const focusedElement = await page.evaluate(() => {
        const element = document.activeElement
        return element instanceof HTMLElement ? { tag: element.tagName, label: element.getAttribute('aria-label') || element.textContent?.trim().slice(0, 80) || '' } : null
      })
      if (!focusedElement || focusedElement.tag === 'BODY') keyboardBlockerCount += 1

      const accessibility = await page.evaluate((mobile) => {
        const candidates = [...document.querySelectorAll('button, input, textarea, select, a[href]')].filter(element => {
          const style = getComputedStyle(element)
          const rect = element.getBoundingClientRect()
          return style.visibility !== 'hidden' && style.display !== 'none' && rect.width > 0 && rect.height > 0
        })
        const missingLabelCandidates = candidates.filter(element => {
          const hasAssociatedLabel = 'labels' in element && Boolean(element.labels?.length)
          const text = (element.getAttribute('aria-label') || element.getAttribute('title') || element.textContent || element.getAttribute('placeholder') || '').trim()
          return !hasAssociatedLabel && !text
        }).map(element => ({ tag: element.tagName, className: element.className, html: element.outerHTML.slice(0, 240) }))
        const criticalSmallTargetCandidates = mobile ? candidates.filter(element => {
          if (!element.closest('.assistant-composer, .bottom-navigation, .app-drawer')) return false
          if (element instanceof HTMLElement && element.tabIndex < 0) return false
          const rect = element.getBoundingClientRect()
          return rect.width < 40 || rect.height < 40
        }).map(element => { const rect = element.getBoundingClientRect(); return { tag: element.tagName, className: element.className, width: rect.width, height: rect.height, html: element.outerHTML.slice(0, 240) } }) : []
        const composer = document.querySelector('.assistant-composer')?.getBoundingClientRect()
        const bottomNavigation = document.querySelector('.bottom-navigation')?.getBoundingClientRect()
        const composerOccluded = Boolean(mobile && composer && bottomNavigation && composer.bottom > bottomNavigation.top + 1)
        return { missingLabels: missingLabelCandidates.length, missingLabelCandidates, criticalSmallTargets: criticalSmallTargetCandidates.length, criticalSmallTargetCandidates, composerOccluded }
      }, scenario.width <= 390)
      missingCriticalLabelCount += accessibility.missingLabels
      touchTargetP1Count += accessibility.criticalSmallTargets
      if (accessibility.composerOccluded) focusLossBlockerCount += 1

      let screenshotFile = null
      let screenshotSha256 = null
      let pixelProofSha256 = null
      if (scenario.screenshot) {
        screenshotFile = `${scenario.id}-${scenario.width}.png`
        const pixels = await page.screenshot({ path: path.join(screenshotRoot, screenshotFile), fullPage: false })
        const proof = await expected.screenshot()
        screenshotSha256 = hash(pixels)
        pixelProofSha256 = hash(proof)
      }

      consoleErrorCount += consoleErrors.length
      pageErrorCount += pageErrors.length
      manifest.push({
        id: scenario.id,
        viewport: { width: scenario.width, height },
        route: scenario.route,
        state: scenario.fixtureState || 'authorized',
        fixtureSource: 'production dist + tests/fixtures/final-ui-visual-fixture-backend.mjs (TEST ONLY)',
        scrollState: 'top/default',
        focusState: 'DEFAULT_THEN_KEYBOARD_TAB',
        expectedVisibleObject: scenario.expected,
        expectedSelector: scenario.selector,
        expectedVisibleInViewport,
        routeSanity,
        consoleErrors,
        pageErrors,
        responseFailures,
        focusedElement,
        accessibility,
        screenshotFile,
        screenshotSha256,
        pixelProofSha256,
      })
      await context.close()
    }

    const summary = {
      browserRuntimeSmoke: consoleErrorCount === 0 && pageErrorCount === 0 && staleFrameCount === 0 && expectedObjectMismatchCount === 0,
      scenarioCount: manifest.length,
      screenshotCount: manifest.filter(item => item.screenshotFile).length,
      consoleErrorCount,
      pageErrorCount,
      staleFrameCount,
      expectedObjectMismatchCount,
      keyboardBlockerCount,
      focusLossBlockerCount,
      missingCriticalLabelCount,
      touchTargetP1Count,
      productionRuntime: true,
      deterministicStrategy: 'fresh-context; viewport-before-navigation; exact-route-state; route-selector; fonts-ready; two-frame-stability; viewport-proof; pixel-proof; route-sanity',
    }
    await writeFile(manifestPath, `${JSON.stringify({ summary, scenarios: manifest }, null, 2)}\n`, 'utf8')
    await writeFile(runtimePath, [
      `BROWSER_RUNTIME_SMOKE = ${summary.browserRuntimeSmoke ? 'PASS' : 'FAIL'}`,
      `SCENARIO_COUNT = ${summary.scenarioCount}`,
      `SCREENSHOT_COUNT = ${summary.screenshotCount}`,
      `CONSOLE_ERROR_COUNT = ${consoleErrorCount}`,
      `PAGE_ERROR_COUNT = ${pageErrorCount}`,
      `STALE_FRAME_SCREENSHOT_COUNT = ${staleFrameCount}`,
      `SCREENSHOT_EXPECTED_OBJECT_VISUAL_MISMATCH_COUNT = ${expectedObjectMismatchCount}`,
      `KEYBOARD_BLOCKER_COUNT = ${keyboardBlockerCount}`,
      `FOCUS_LOSS_BLOCKER_COUNT = ${focusLossBlockerCount}`,
      `MISSING_CRITICAL_LABEL_COUNT = ${missingCriticalLabelCount}`,
      `TOUCH_TARGET_P1_COUNT = ${touchTargetP1Count}`,
    ].join('\n') + '\n', 'utf8')
    if (!summary.browserRuntimeSmoke || keyboardBlockerCount || focusLossBlockerCount || missingCriticalLabelCount || touchTargetP1Count) throw new Error(`Runtime gate failed: ${JSON.stringify(summary)}`)
    console.log(`P9_BROWSER_RUNTIME_SMOKE = PASS (${manifest.length}/${manifest.length})`)
  } finally {
    await browser.close()
  }
}

try {
  await run()
} catch (error) {
  const logs = Object.fromEntries(processes.map(item => [item.label, item.logs()]))
  await mkdir(outputRoot, { recursive: true })
  await writeFile(path.join(outputRoot, 'P9_BROWSER_RUNTIME_FAILURE.json'), `${JSON.stringify({ error: error instanceof Error ? error.stack : String(error), logs }, null, 2)}\n`, 'utf8')
  throw error
} finally {
  for (const item of processes.reverse()) item.child.kill('SIGTERM')
}
