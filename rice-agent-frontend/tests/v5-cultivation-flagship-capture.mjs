/** TEST ONLY: Cultivation responsive/state finalization evidence from the real production component. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_CULTIVATION_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_CULTIVATION_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_CULTIVATION_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_CULTIVATION_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const screenshotRoot = path.join(artifactRoot, 'visual', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(screenshotRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const ready = [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]].map(([width, height]) => ({ id: `READY_${width}`, kind: 'READY', file: `V5_CULTIVATION_FINAL_READY_${width}.png`, width, height, selectContext: true, check: true, expectedAction: '生成栽培方案' }))
const scenarios = [
  ...ready,
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `BLOCKED_SERVICE_${width}`, kind: 'BLOCKED_SERVICE', file: `V5_CULTIVATION_FINAL_BLOCKED_SERVICE_${width}.png`, width, height, fixtureState: 'degraded', selectContext: true })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `RUNNING_${width}`, kind: 'RUNNING', file: `V5_CULTIVATION_FINAL_RUNNING_${width}.png`, width, height, fixtureState: 'existing-task', selectContext: true, check: true, expectedAction: '查看已有任务' })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `RESULT_${width}`, kind: 'RESULT', file: `V5_CULTIVATION_FINAL_RESULT_${width}.png`, width, height, fixtureState: 'existing-result', selectContext: true, check: true, expectedAction: '查看已有成果' })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `MISSING_SCOPE_${width}`, kind: 'MISSING_SCOPE', file: `V5_CULTIVATION_FINAL_MISSING_SCOPE_${width}.png`, width, height })),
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
  const context = await browser.newContext({ viewport: { width: scenario.width, height: scenario.height }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []
  const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(error.message))
  try {
    const query = new URLSearchParams({ route: '/expert/cultivation' })
    if (scenario.fixtureState) query.set('fixtureState', scenario.fixtureState)
    const url = `${origin}/?${query}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('.professional-workbench[data-visual-ready]').waitFor({ state: 'visible', timeout: 30000 })
    await page.waitForFunction(() => document.querySelector('.professional-application-header__status .app-status')?.textContent?.trim() !== '正在检查服务')
    if (scenario.selectContext) await selectContext(page)
    if (scenario.check) await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
    if (scenario.expectedAction) await page.getByRole('button', { name: scenario.expectedAction, exact: true }).waitFor({ state: 'visible', timeout: 15000 })
    await settle(page)

    const firstStage = page.locator('.professional-stage-awareness button').first()
    await firstStage.focus()
    const stageFocusVisible = await firstStage.evaluate(element => {
      const style = getComputedStyle(element)
      return parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none'
    })
    await page.evaluate(() => {
      window.__cultivationScrollBehavior = null
      window.__cultivationOriginalScrollIntoView = Element.prototype.scrollIntoView
      Element.prototype.scrollIntoView = function (options) { window.__cultivationScrollBehavior = options?.behavior || null }
    })
    await firstStage.click()
    const reducedMotionBehavior = await page.evaluate(() => {
      const behavior = window.__cultivationScrollBehavior
      Element.prototype.scrollIntoView = window.__cultivationOriginalScrollIntoView
      return behavior
    })
    await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
    await settle(page)

    const evidence = await page.evaluate(({ id, kind, width, height }) => {
      const visible = selector => [...document.querySelectorAll(selector)].filter(element => {
        const box = element.getBoundingClientRect()
        return box.width > 0 && box.height > 0
      })
      const dimensions = selector => visible(selector).map(element => {
        const box = element.getBoundingClientRect()
        return { width: box.width, height: box.height, top: box.top, left: box.left, right: box.right, bottom: box.bottom }
      })
      const buttons = visible('.submit-area button')
      const check = buttons.find(element => element.textContent?.trim() === '检查分析条件')
      const sourceFacts = dimensions('.cultivation-source__facts > div')
      const selectedValues = visible('.context-selector select').map(element => element.value)
      const currentStage = document.querySelector('.professional-stage-awareness [aria-current="step"]')
      return {
        id,
        kind,
        viewport: { width: innerWidth, height: innerHeight, expectedWidth: width, expectedHeight: height },
        route: document.body.dataset.visualRoute,
        toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
        horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
        documentWidth: document.documentElement.scrollWidth,
        globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
        secondSidebarCount: document.querySelectorAll('.professional-tool-workspace aside, .professional-tool-workspace [class*="local-rail"]').length,
        permanentRightRailCount: document.querySelectorAll('.app-shell__context').length,
        marketingHeroCount: document.querySelectorAll('.hero, [class*="marketing-hero"], .tool-header').length,
        stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
        currentStageCount: document.querySelectorAll('.professional-stage-awareness [aria-current="step"]').length,
        currentStageText: currentStage?.textContent?.replace(/\s+/g, ' ').trim() || '',
        currentStageComplete: Boolean(currentStage?.closest('li')?.classList.contains('is-complete')),
        stageTargets: dimensions('.professional-stage-awareness button'),
        selectedValues,
        sourceFactText: visible('.cultivation-source__facts > div').map(element => element.textContent?.replace(/\s+/g, ' ').trim()),
        sourceFactTargets: sourceFacts,
        sourceFactRows: new Set(sourceFacts.map(item => Math.round(item.top))).size,
        sourceIdentity: dimensions('.cultivation-source__identity')[0] || null,
        assetSelectorCount: document.querySelectorAll('.asset-selector').length,
        doseControlCount: document.querySelectorAll('.standard-parameters, [role="radiogroup"]').length,
        mapCount: document.querySelectorAll('.map, [class*="map-canvas"], [class*="gis"]').length,
        downloadActionCount: buttons.filter(element => /下载/.test(element.textContent || '')).length,
        actionLabels: buttons.map(element => element.textContent?.trim()),
        actionTargets: dimensions('.submit-area button'),
        selectTargets: dimensions('.context-selector .app-select-wrap'),
        primaryActionPresent: buttons.some(element => element.textContent?.trim() === '生成栽培方案'),
        checkDisabled: check?.disabled ?? null,
        checkNativeDisabled: check?.matches(':disabled') ?? null,
        checkCursor: check ? getComputedStyle(check).cursor : null,
        headerReadiness: document.querySelector('.professional-readiness-chip')?.textContent?.replace(/\s+/g, ' ').trim() || '',
        executionTitle: document.querySelector('.submit-area h2')?.textContent?.trim() || '',
        workbenchWidth: document.querySelector('.professional-workbench')?.getBoundingClientRect().width || 0,
        activeElement: document.activeElement?.tagName || '',
      }
    }, { id: scenario.id, kind: scenario.kind, width: scenario.width, height: scenario.height })

    const pixels = await page.screenshot({ path: path.join(screenshotRoot, scenario.file), animations: 'disabled' })
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
    await settle(page)
    const scrollSafety = await page.evaluate(width => {
      if (width > 768) return { bottomNavOcclusion: false, lastContentScrollSafe: true }
      const execution = document.querySelector('.submit-area')?.getBoundingClientRect()
      const nav = document.querySelector('.global-sidebar')?.getBoundingClientRect()
      return {
        bottomNavOcclusion: Boolean(execution && nav && execution.bottom > nav.top && execution.top < nav.bottom),
        lastContentScrollSafe: Boolean(execution && nav && execution.bottom <= nav.top + 1),
      }
    }, scenario.width)
    const mobileTargets = [...evidence.stageTargets, ...evidence.selectTargets, ...evidence.actionTargets]
    return {
      ...evidence,
      ...scrollSafety,
      stageFocusVisible,
      reducedMotionBehavior,
      touchTargetsPass: scenario.width > 768 || mobileTargets.every(target => target.width >= 44 && target.height >= 44),
      consoleErrors,
      pageErrors,
      file: scenario.file,
      sha256: createHash('sha256').update(pixels).digest('hex'),
    }
  } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  const evidence = []
  for (const scenario of scenarios) evidence.push(await capture(browser, scenario))
  const byKind = kind => evidence.filter(item => item.kind === kind)
  const readyEvidence = byKind('READY')
  const blockedEvidence = byKind('BLOCKED_SERVICE')
  const runningEvidence = byKind('RUNNING')
  const resultEvidence = byKind('RESULT')
  const missingEvidence = byKind('MISSING_SCOPE')
  const assertions = {
    responsive: readyEvidence.length === 5 && readyEvidence.every(item => item.viewport.width === item.viewport.expectedWidth && item.viewport.height === item.viewport.expectedHeight && item.primaryActionPresent && item.currentStageText.includes('执行与交接')),
    blockedService: blockedEvidence.length === 2 && blockedEvidence.every(item => !item.primaryActionPresent && item.checkDisabled && item.checkNativeDisabled && item.checkCursor === 'not-allowed' && /服务暂不可用/.test(item.executionTitle)),
    running: runningEvidence.length === 2 && runningEvidence.every(item => item.actionLabels.includes('查看已有任务') && !item.primaryActionPresent && /栽培方案任务/.test(`${item.headerReadiness} ${item.executionTitle}`)),
    result: resultEvidence.length === 2 && resultEvidence.every(item => item.actionLabels.includes('查看已有任务') && item.actionLabels.includes('查看已有成果') && !item.primaryActionPresent && item.downloadActionCount === 0),
    missingScope: missingEvidence.length === 2 && missingEvidence.every(item => Boolean(item.selectedValues[0]) && !item.selectedValues[1] && !item.selectedValues[2] && item.currentStageText.includes('生产范围') && !item.primaryActionPresent && item.checkDisabled),
    stageSemantics: evidence.every(item => item.stageCount === 3 && item.currentStageCount === 1 && !item.currentStageComplete),
    sourceFacts: readyEvidence.every(item => item.sourceFactText.length === 4 && item.sourceFactTargets.every(fact => fact.left >= 0 && fact.right <= item.viewport.width + 1)) && readyEvidence.filter(item => item.viewport.width === 768).every(item => item.sourceFactRows >= 2) && readyEvidence.filter(item => item.viewport.width === 390).every(item => item.sourceFactRows === 4),
    structure: evidence.every(item => item.toolKey === 'cultivation' && !item.horizontalOverflow && item.globalSidebarCount === 1 && item.secondSidebarCount === 0 && item.permanentRightRailCount === 0 && item.marketingHeroCount === 0 && item.assetSelectorCount === 0 && item.doseControlCount === 0 && item.mapCount === 0),
    desktopWidth: readyEvidence.filter(item => item.viewport.width >= 1440).every(item => item.workbenchWidth <= 1280),
    accessibility: evidence.every(item => item.stageFocusVisible && item.reducedMotionBehavior === 'auto' && item.activeElement === 'BODY' && item.touchTargetsPass && !item.bottomNavOcclusion && item.lastContentScrollSafe),
    runtime: evidence.every(item => item.consoleErrors.length === 0 && item.pageErrors.length === 0),
  }
  if (Object.values(assertions).some(value => !value)) throw new Error(`Cultivation finalization assertions failed: ${JSON.stringify({ assertions, evidence }, null, 2)}`)
  await writeFile(path.join(runtimeRoot, 'CULTIVATION_FINALIZATION_BROWSER_METRICS.json'), `${JSON.stringify({ assertions, evidence }, null, 2)}\n`, 'utf8')
  console.log(`V5_CULTIVATION_FINALIZATION_CAPTURE=PASS scenarios=${evidence.length}`)
} finally { await browser.close() }
