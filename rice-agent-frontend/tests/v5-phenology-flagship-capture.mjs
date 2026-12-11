/** TEST ONLY: Phenology V5 1440 flagship evidence from the production component. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_PHENOLOGY_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_PHENOLOGY_ARTIFACT_ROOT ? path.resolve(process.env.V5_PHENOLOGY_ARTIFACT_ROOT) : path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_runtime', 'ITERATION_1')
const screenshotRoot = path.join(artifactRoot, 'visual', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(screenshotRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const scenarios = [
  { id: 'READY', file: 'V5_PHENOLOGY_FLAGSHIP_1440_FINAL.png', check: true, expectedAction: '预测生育期' },
  { id: 'BLOCKED_SERVICE', file: 'V5_PHENOLOGY_BLOCKED_SERVICE_1440.png', fixtureState: 'degraded', expectedText: '生育期预测服务暂不可用' },
  { id: 'RESULT', file: 'V5_PHENOLOGY_RESULT_HANDOFF_1440.png', fixtureState: 'existing-result', check: true, expectedAction: '查看已有成果' },
]

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function selectContext(page) {
  const selects = page.locator('.context-selector select')
  await selects.nth(0).selectOption('farm_visual_001')
  await selects.nth(1).selectOption('field_visual_001')
  await selects.nth(2).selectOption('season_visual_001')
}

async function capture(browser, scenario) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []
  const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(error.message))
  try {
    const query = new URLSearchParams({ route: '/expert/phenology' })
    if (scenario.fixtureState) query.set('fixtureState', scenario.fixtureState)
    const url = `${origin}/?${query}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('.professional-workbench[data-visual-ready]').waitFor({ state: 'visible', timeout: 30000 })
    await page.waitForFunction(() => document.querySelector('.professional-application-header__status .app-status')?.textContent?.trim() !== '正在检查服务')
    await selectContext(page)
    if (scenario.check) await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
    if (scenario.expectedAction) await page.getByRole('button', { name: scenario.expectedAction, exact: true }).waitFor({ state: 'visible', timeout: 15000 })
    if (scenario.expectedText) await page.getByText(scenario.expectedText, { exact: false }).first().waitFor({ state: 'visible', timeout: 15000 })
    await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
    await settle(page)
    const evidence = await page.evaluate(id => {
      const visibleText = document.body.innerText
      const buttons = [...document.querySelectorAll('.submit-area button')].map(button => ({ label: button.textContent?.trim() || '', disabled: button.disabled }))
      const current = document.querySelector('.professional-stage-awareness [aria-current="step"]')
      return {
        id,
        viewport: { width: innerWidth, height: innerHeight },
        route: document.body.dataset.visualRoute,
        toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
        horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
        globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
        contextRailCount: document.querySelectorAll('.app-shell__context').length,
        secondSidebarCount: document.querySelectorAll('.phenology-workspace aside, .phenology-workspace [class*="local-rail"]').length,
        marketingHeroCount: document.querySelectorAll('.hero, [class*="marketing-hero"], .tool-header').length,
        stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
        currentStageCount: document.querySelectorAll('.professional-stage-awareness [aria-current="step"]').length,
        currentStageText: current?.textContent?.replace(/\s+/g, ' ').trim() || '',
        factText: [...document.querySelectorAll('.phenology-basis__facts > div')].map(node => node.textContent?.replace(/\s+/g, ' ').trim()),
        buttons,
        primaryPredictionActionCount: buttons.filter(button => button.label === '预测生育期').length,
        timelineCount: document.querySelectorAll('.phenology-workspace time, .phenology-workspace [class*="timeline"], .phenology-workspace canvas').length,
        visiblePredictedDateClaim: /预计(抽穗|成熟|收获)|预测日期[:：]/.test(visibleText),
        defaultFocusBody: document.activeElement === document.body,
      }
    }, scenario.id)
    const pixels = await page.screenshot({ path: path.join(screenshotRoot, scenario.file), animations: 'disabled' })
    return { ...evidence, file: scenario.file, url, consoleErrors, pageErrors, screenshotSha256: createHash('sha256').update(pixels).digest('hex') }
  } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  const evidence = []
  for (const scenario of scenarios) evidence.push(await capture(browser, scenario))
  const byId = Object.fromEntries(evidence.map(item => [item.id, item]))
  const assertions = {
    viewport1440: evidence.every(item => item.viewport.width === 1440 && item.viewport.height === 900),
    correctRouteAndTool: evidence.every(item => item.route === 'expert-phenology' && item.toolKey === 'phenology'),
    singleGlobalSidebar: evidence.every(item => item.globalSidebarCount === 1),
    noSecondSidebar: evidence.every(item => item.secondSidebarCount === 0),
    noPermanentRail: evidence.every(item => item.contextRailCount === 0),
    noMarketingHero: evidence.every(item => item.marketingHeroCount === 0),
    threeStagesOneCurrent: evidence.every(item => item.stageCount === 3 && item.currentStageCount === 1),
    registeredBasisVisible: evidence.every(item => item.factText.join('|').includes('盐粳 15') && item.factText.join('|').includes('2026-05-18') && item.factText.join('|').includes('2026-06-12')),
    readyActionTruthSafe: byId.READY.primaryPredictionActionCount === 1,
    blockedHasNoPrimaryAction: byId.BLOCKED_SERVICE.primaryPredictionActionCount === 0,
    resultHasRealHandoff: byId.RESULT.buttons.some(button => button.label === '查看已有成果'),
    noFabricatedTimelineOrDates: evidence.every(item => item.timelineCount === 0 && !item.visiblePredictedDateClaim),
    noHorizontalOverflow: evidence.every(item => !item.horizontalOverflow),
    defaultFocusClean: evidence.every(item => item.defaultFocusBody),
    runtimeClean: evidence.every(item => item.consoleErrors.length === 0 && item.pageErrors.length === 0),
  }
  if (Object.values(assertions).some(value => !value)) throw new Error(`Phenology capture assertions failed: ${JSON.stringify({ assertions, evidence }, null, 2)}`)
  await writeFile(path.join(runtimeRoot, 'PHENOLOGY_BROWSER_METRICS.json'), `${JSON.stringify({ assertions, evidence }, null, 2)}\n`, 'utf8')
  console.log(`V5_PHENOLOGY_FLAGSHIP_CAPTURE=PASS scenarios=${evidence.length}`)
} finally { await browser.close() }
