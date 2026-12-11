/** TEST ONLY: Phenology responsive/state finalization from production components. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_PHENOLOGY_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_PHENOLOGY_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_PHENOLOGY_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const screenshotRoot = path.join(artifactRoot, 'visual', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(screenshotRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const ready = [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]].map(([width, height]) => ({
  id: `READY_${width}`, kind: 'READY', file: `V5_PHENOLOGY_FINAL_READY_${width}.png`, width, height, selectContext: true, check: true, expectedAction: '预测生育期',
}))
const scenarios = [
  ...ready,
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `BLOCKED_SERVICE_${width}`, kind: 'BLOCKED_SERVICE', file: `V5_PHENOLOGY_FINAL_BLOCKED_SERVICE_${width}.png`, width, height, fixtureState: 'degraded', selectContext: true })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `RESULT_${width}`, kind: 'RESULT', file: `V5_PHENOLOGY_FINAL_RESULT_${width}.png`, width, height, fixtureState: 'existing-result', selectContext: true, check: true, expectedAction: '查看已有成果' })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `MISSING_SCOPE_${width}`, kind: 'MISSING_SCOPE', file: `V5_PHENOLOGY_FINAL_MISSING_SCOPE_${width}.png`, width, height })),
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

async function focusAndMotionAudit(page) {
  const firstStage = page.locator('.professional-stage-awareness button').first()
  await firstStage.focus()
  const stageFocusVisible = await firstStage.evaluate(element => {
    const style = getComputedStyle(element)
    return parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none'
  })
  await page.evaluate(() => {
    window.__phenologyScrollBehavior = null
    window.__phenologyOriginalScrollIntoView = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function (options) {
      window.__phenologyScrollBehavior = options?.behavior || null
    }
  })
  await firstStage.click()
  const reducedMotionBehavior = await page.evaluate(() => {
    const behavior = window.__phenologyScrollBehavior
    Element.prototype.scrollIntoView = window.__phenologyOriginalScrollIntoView
    return behavior
  })
  return { stageFocusVisible, reducedMotionBehavior }
}

async function positionForScreenshot(page, scenario) {
  if (scenario.width === 390) {
    if (scenario.kind === 'READY') {
      await page.evaluate(() => window.scrollTo(0, 0))
      await settle(page)
      await page.screenshot({ path: path.join(screenshotRoot, 'V5_PHENOLOGY_FINAL_READY_390_TOP.png'), animations: 'disabled' })
    }
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
  } else {
    await page.evaluate(() => window.scrollTo(0, 0))
  }
  await page.evaluate(() => { if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
  await settle(page)
}

async function capture(browser, scenario) {
  const context = await browser.newContext({ viewport: { width: scenario.width, height: scenario.height }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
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
    if (scenario.selectContext) await selectContext(page)
    if (scenario.check) await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
    if (scenario.expectedAction) await page.getByRole('button', { name: scenario.expectedAction, exact: true }).waitFor({ state: 'visible', timeout: 15000 })
    if (scenario.kind === 'BLOCKED_SERVICE') await page.getByText('生育期预测服务暂不可用', { exact: false }).first().waitFor({ state: 'visible', timeout: 15000 })
    await settle(page)

    const motion = await focusAndMotionAudit(page)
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
      const facts = dimensions('.phenology-basis__facts > div')
      const currentStage = document.querySelector('.professional-stage-awareness [aria-current="step"]')
      const visibleText = document.body.innerText
      return {
        id,
        kind,
        viewport: { width: innerWidth, height: innerHeight, expectedWidth: width, expectedHeight: height },
        route: document.body.dataset.visualRoute,
        toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
        horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
        documentWidth: document.documentElement.scrollWidth,
        globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
        secondSidebarCount: document.querySelectorAll('.phenology-workspace aside, .phenology-workspace [class*="local-rail"]').length,
        permanentRightRailCount: document.querySelectorAll('.app-shell__context').length,
        marketingHeroCount: document.querySelectorAll('.hero, [class*="marketing-hero"], .tool-header').length,
        stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
        currentStageCount: document.querySelectorAll('.professional-stage-awareness [aria-current="step"]').length,
        currentStageText: currentStage?.textContent?.replace(/\s+/g, ' ').trim() || '',
        currentStageComplete: Boolean(currentStage?.closest('li')?.classList.contains('is-complete')),
        stageTargets: dimensions('.professional-stage-awareness button'),
        selectedValues: visible('.context-selector select').map(element => element.value),
        labelledSelectCount: visible('.context-selector select').filter(element => element.labels?.length).length,
        factText: visible('.phenology-basis__facts > div').map(element => element.textContent?.replace(/\s+/g, ' ').trim()),
        factTargets: facts,
        factRows: new Set(facts.map(item => Math.round(item.top))).size,
        actionLabels: buttons.map(element => element.textContent?.trim()),
        actionTargets: dimensions('.submit-area button'),
        selectTargets: dimensions('.context-selector .app-select-wrap'),
        primaryActionPresent: buttons.some(element => element.textContent?.trim() === '预测生育期'),
        taskHandoffPresent: buttons.some(element => element.textContent?.trim() === '查看已有任务'),
        resultHandoffPresent: buttons.some(element => element.textContent?.trim() === '查看已有成果'),
        checkDisabled: check?.disabled ?? null,
        checkNativeDisabled: check?.matches(':disabled') ?? null,
        checkCursor: check ? getComputedStyle(check).cursor : null,
        headerReadiness: document.querySelector('.professional-readiness-chip')?.textContent?.replace(/\s+/g, ' ').trim() || '',
        executionTitle: document.querySelector('.submit-area h2')?.textContent?.trim() || '',
        timelineCount: document.querySelectorAll('.phenology-workspace time, .phenology-workspace [class*="timeline"], .phenology-workspace canvas, .phenology-workspace svg[class*="chart"]').length,
        visiblePredictedDateClaim: /预计(抽穗|成熟|收获)|预测日期[:：]/.test(visibleText),
        confidenceWidgetCount: document.querySelectorAll('.phenology-workspace [class*="confidence"], .phenology-workspace [aria-label*="置信度"]').length,
        mapCount: document.querySelectorAll('.phenology-workspace .map, .phenology-workspace [class*="map-canvas"], .phenology-workspace [class*="gis"]').length,
        downloadActionCount: buttons.filter(element => /下载/.test(element.textContent || '')).length,
        activeElement: document.activeElement?.tagName || '',
      }
    }, { id: scenario.id, kind: scenario.kind, width: scenario.width, height: scenario.height })

    await positionForScreenshot(page, scenario)
    const pixels = await page.screenshot({ path: path.join(screenshotRoot, scenario.file), animations: 'disabled' })
    const scrollSafety = await page.evaluate(width => {
      if (width > 768) return { bottomNavOcclusion: false, lastContentScrollSafe: true }
      const execution = document.querySelector('.submit-area')?.getBoundingClientRect()
      const nav = document.querySelector('.global-sidebar')?.getBoundingClientRect()
      return {
        bottomNavOcclusion: Boolean(execution && nav && execution.bottom > nav.top + 1 && execution.top < nav.bottom),
        lastContentScrollSafe: Boolean(execution && nav && execution.bottom <= nav.top + 1),
      }
    }, scenario.width)
    const mobileTargets = [...evidence.stageTargets, ...evidence.selectTargets, ...evidence.actionTargets]

    let resultDetail = null
    if (scenario.id === 'RESULT_1440') {
      await page.getByRole('button', { name: '查看已有成果', exact: true }).click()
      await page.locator('.result-detail-page__panel').waitFor({ state: 'visible', timeout: 15000 })
      await page.getByText('生育进程与关键节点', { exact: true }).waitFor({ state: 'visible', timeout: 15000 })
      await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
      await settle(page)
      const detailPixels = await page.screenshot({ path: path.join(screenshotRoot, 'V5_PHENOLOGY_FINAL_RESULT_DETAIL_1440.png'), animations: 'disabled' })
      resultDetail = {
        route: new URL(page.url()).pathname,
        hasProviderTimeline: await page.locator('.phenology-result time').count() > 0,
        hasEvidenceTab: await page.getByRole('tab', { name: '依据', exact: true }).count() > 0,
        sha256: createHash('sha256').update(detailPixels).digest('hex'),
      }
    }

    return {
      ...evidence,
      ...scrollSafety,
      ...motion,
      touchTargetsPass: scenario.width > 768 || mobileTargets.every(target => target.width >= 44 && target.height >= 44),
      consoleErrors,
      pageErrors,
      file: scenario.file,
      url,
      sha256: createHash('sha256').update(pixels).digest('hex'),
      resultDetail,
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
  const resultEvidence = byKind('RESULT')
  const missingEvidence = byKind('MISSING_SCOPE')
  const assertions = {
    responsive: readyEvidence.length === 5 && readyEvidence.every(item => item.viewport.width === item.viewport.expectedWidth && item.viewport.height === item.viewport.expectedHeight && item.primaryActionPresent && item.currentStageText.includes('执行与交接')),
    blockedService: blockedEvidence.length === 2 && blockedEvidence.every(item => !item.primaryActionPresent && item.checkDisabled && item.checkNativeDisabled && item.checkCursor === 'not-allowed' && /服务暂不可用/.test(`${item.headerReadiness} ${item.executionTitle}`)),
    resultHandoff: resultEvidence.length === 2 && resultEvidence.every(item => item.taskHandoffPresent && item.resultHandoffPresent && !item.primaryActionPresent && item.downloadActionCount === 0),
    resultBoundary: Boolean(resultEvidence.find(item => item.id === 'RESULT_1440')?.resultDetail?.hasProviderTimeline && resultEvidence.find(item => item.id === 'RESULT_1440')?.resultDetail?.hasEvidenceTab),
    missingScope: missingEvidence.length === 2 && missingEvidence.every(item => Boolean(item.selectedValues[0]) && !item.selectedValues[1] && !item.selectedValues[2] && item.currentStageText.includes('生产范围') && !item.primaryActionPresent && item.checkDisabled),
    stageSemantics: evidence.every(item => item.stageCount === 3 && item.currentStageCount === 1 && !item.currentStageComplete),
    registeredBasis: readyEvidence.every(item => item.factText.length === 4 && item.factText.join('|').includes('盐粳 15') && item.factText.join('|').includes('2026-05-18') && item.factText.join('|').includes('2026-06-12') && item.factTargets.every(fact => fact.left >= 0 && fact.right <= item.viewport.width + 1)),
    responsiveBasis: readyEvidence.filter(item => item.viewport.width === 768).every(item => item.factRows >= 2) && readyEvidence.filter(item => item.viewport.width === 390).every(item => item.factRows === 4),
    structure: evidence.every(item => item.route === 'expert-phenology' && item.toolKey === 'phenology' && !item.horizontalOverflow && item.globalSidebarCount === 1 && item.secondSidebarCount === 0 && item.permanentRightRailCount === 0 && item.marketingHeroCount === 0 && item.mapCount === 0),
    truthSafe: evidence.every(item => item.timelineCount === 0 && !item.visiblePredictedDateClaim && item.confidenceWidgetCount === 0 && item.downloadActionCount === 0),
    accessibility: evidence.every(item => item.labelledSelectCount === 3 && item.stageFocusVisible && item.reducedMotionBehavior === 'auto' && item.touchTargetsPass && !item.bottomNavOcclusion && item.lastContentScrollSafe && item.activeElement === 'BODY'),
    runtimeClean: evidence.every(item => item.consoleErrors.length === 0 && item.pageErrors.length === 0),
  }
  if (Object.values(assertions).some(value => !value)) throw new Error(`Phenology finalization assertions failed: ${JSON.stringify({ assertions, evidence }, null, 2)}`)
  const result = {
    generatedAt: new Date().toISOString(),
    authoritativeStageCount: 3,
    authoritativeStageModel: '01 生产范围 -> 02 预测依据 -> 03 执行与交接',
    missingScopeVisualFixture: 'PASS',
    runningVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
    gisVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED',
    downloadVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED',
    assertions,
    evidence,
  }
  await writeFile(path.join(runtimeRoot, 'PHENOLOGY_FINALIZATION_BROWSER_EVIDENCE.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
  await writeFile(path.join(screenshotRoot, 'V5_PHENOLOGY_FINAL_SCREENSHOT_MANIFEST.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
  console.log(`V5_PHENOLOGY_FINALIZATION_CAPTURE=PASS scenarios=${evidence.length}`)
} finally { await browser.close() }
