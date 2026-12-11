/** TEST ONLY: Satellite 1440 flagship capture from production components. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_SATELLITE_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_SATELLITE_ARTIFACT_ROOT ? path.resolve(process.env.V5_SATELLITE_ARTIFACT_ROOT) : path.resolve('..', 'V5_SATELLITE_FLAGSHIP_runtime', 'ITERATION_1')
const screenshotRoot = path.join(artifactRoot, 'visual', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(screenshotRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const scenarios = [
  { id: 'READY', file: 'V5_SATELLITE_FLAGSHIP_1440_FINAL.png' },
  { id: 'BLOCKED_SERVICE', file: 'V5_SATELLITE_FLAGSHIP_BLOCKED_SERVICE_1440.png', fixtureState: 'degraded' },
]

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function selectScopeAndAoi(page) {
  const selects = page.locator('.context-selector select')
  await selects.nth(0).selectOption('farm_visual_001')
  await selects.nth(2).selectOption('season_visual_001')
  await page.getByRole('checkbox', { name: /已确认真实 AOI/ }).check()
}

async function capture(browser, scenario) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []
  const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(error.message))
  try {
    const query = new URLSearchParams({ route: '/expert/satellite' })
    if (scenario.fixtureState) query.set('fixtureState', scenario.fixtureState)
    const url = `${origin}/?${query}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('.satellite-workspace[data-tool-specialization="satellite"]').waitFor({ state: 'visible', timeout: 30000 })
    await selectScopeAndAoi(page)
    if (scenario.id === 'READY') {
      await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
      await page.getByRole('button', { name: '生成追肥处方', exact: true }).waitFor({ state: 'visible', timeout: 15000 })
    } else {
      await page.getByRole('button', { name: '检查分析条件', exact: true }).waitFor({ state: 'visible', timeout: 15000 })
    }
    await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
    await settle(page)
    const pixels = await page.screenshot({ path: path.join(screenshotRoot, scenario.file), animations: 'disabled' })
    const evidence = await page.evaluate(() => {
      const visible = selector => [...document.querySelectorAll(selector)].filter(element => { const style = getComputedStyle(element); const rect = element.getBoundingClientRect(); return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0 })
      const current = document.querySelector('.professional-stage-awareness li.is-current')
      const execution = document.querySelector('.submit-area--execution-bar')?.getBoundingClientRect()
      const buttons = visible('button').map(button => button.textContent?.replace(/\s+/g, ' ').trim())
      return {
        route: document.body.dataset.visualRoute,
        toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
        viewport: { width: innerWidth, height: innerHeight },
        stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
        currentStageCount: document.querySelectorAll('.professional-stage-awareness li.is-current').length,
        currentStageComplete: Boolean(current?.classList.contains('is-complete')),
        currentStageText: current?.textContent?.replace(/\s+/g, ''),
        checkedAoi: document.querySelector('.aoi-input input')?.checked === true,
        fieldValue: document.querySelectorAll('.context-selector select')[1]?.value,
        primaryPresent: buttons.includes('生成追肥处方'),
        checkDisabled: document.querySelector('.submit-area__actions button')?.disabled === true,
        executionInViewport: Boolean(execution && execution.bottom <= innerHeight + 1),
        horizontalOverflow: document.documentElement.scrollWidth > innerWidth + 1,
        globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
        secondSidebarCount: document.querySelectorAll('.satellite-workspace aside, .satellite-workspace [class*="local-rail"]').length,
        permanentRightRailCount: document.querySelectorAll('.satellite-workspace [class*="right-rail"], .satellite-workspace [class*="sidecar"]').length,
        marketingHeroCount: document.querySelectorAll('.satellite-workspace [class*="hero"]').length,
        mapCount: document.querySelectorAll('.satellite-workspace canvas, .satellite-workspace [class*="map"], .satellite-workspace [class*="gis"]').length,
        assetSelectorCount: document.querySelectorAll('.satellite-workspace .asset-selector').length,
        downloadActionCount: buttons.filter(label => /下载|导出/.test(label || '')).length,
        taskHandoffCount: buttons.filter(label => /查看.*任务/.test(label || '')).length,
        resultHandoffCount: buttons.filter(label => /查看.*成果/.test(label || '')).length,
        activeElement: document.activeElement?.tagName,
      }
    })
    return { ...evidence, id: scenario.id, file: scenario.file, url, consoleErrors, pageErrors, sha256: createHash('sha256').update(pixels).digest('hex') }
  } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  const evidence = []
  for (const scenario of scenarios) evidence.push(await capture(browser, scenario))
  const ready = evidence.find(item => item.id === 'READY')
  const blocked = evidence.find(item => item.id === 'BLOCKED_SERVICE')
  const assertions = {
    ready: Boolean(ready?.primaryPresent && !ready.checkDisabled),
    blocked: Boolean(blocked && !blocked.primaryPresent && blocked.checkDisabled),
    strict1440: evidence.every(item => item.viewport.width === 1440 && item.viewport.height === 900),
    stageSemantics: evidence.every(item => item.stageCount === 3 && item.currentStageCount === 1 && !item.currentStageComplete && item.currentStageText?.includes('处方控制与执行')),
    realScope: evidence.every(item => item.checkedAoi && item.fieldValue === '__no_field__'),
    completeFirstScreen: evidence.every(item => item.executionInViewport),
    structure: evidence.every(item => item.route === 'expert-satellite' && item.toolKey === 'satellite' && !item.horizontalOverflow && item.globalSidebarCount === 1 && item.secondSidebarCount === 0 && item.permanentRightRailCount === 0 && item.marketingHeroCount === 0),
    truthSafe: evidence.every(item => item.mapCount === 0 && item.assetSelectorCount === 0 && item.downloadActionCount === 0 && item.taskHandoffCount === 0 && item.resultHandoffCount === 0),
    runtimeClean: evidence.every(item => item.activeElement === 'BODY' && item.consoleErrors.length === 0 && item.pageErrors.length === 0),
  }
  if (Object.values(assertions).some(value => !value)) throw new Error(`Satellite flagship assertions failed: ${JSON.stringify({ assertions, evidence }, null, 2)}`)
  const result = { generatedAt: new Date().toISOString(), stageModel: '01 生产范围 -> 02 空间输入 -> 03 处方控制与执行', runningVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED', resultVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED', gisVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED', downloadVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED', assertions, evidence }
  await writeFile(path.join(runtimeRoot, 'SATELLITE_FLAGSHIP_BROWSER_EVIDENCE.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
  await writeFile(path.join(screenshotRoot, 'V5_SATELLITE_FLAGSHIP_SCREENSHOT_MANIFEST.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
  console.log('V5_SATELLITE_FLAGSHIP_CAPTURE=PASS scenarios=2')
} finally { await browser.close() }
