/** TEST ONLY: Satellite responsive/state finalization from production components. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_SATELLITE_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_SATELLITE_FINALIZATION_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_SATELLITE_FINALIZATION_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_SATELLITE_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const screenshotRoot = path.join(artifactRoot, 'visual', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(screenshotRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const readyAuto = [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]].map(([width, height]) => ({
  id: `READY_AUTO_${width}`, kind: 'READY_AUTO', file: `V5_SATELLITE_FINAL_READY_AUTO_${width}.png`, width, height, scope: true, aoi: true, check: true,
}))
const paired = (kind, fileStem, extra = {}) => [[1440, 900], [390, 844]].map(([width, height]) => ({ id: `${kind}_${width}`, kind, file: `${fileStem}_${width}.png`, width, height, ...extra }))
const scenarios = [
  ...readyAuto,
  ...paired('USER_RANGE', 'V5_SATELLITE_FINAL_USER_RANGE', { scope: true, aoi: true, mode: 'USER_RANGE', minimum: '8', maximum: '10', check: true }),
  ...paired('USER_RANGE_INVALID', 'V5_SATELLITE_FINAL_USER_RANGE_INVALID', { scope: true, aoi: true, mode: 'USER_RANGE', minimum: '12', maximum: '8' }),
  ...paired('AOI_UNCONFIRMED', 'V5_SATELLITE_FINAL_AOI_UNCONFIRMED', { scope: true }),
  ...paired('BLOCKED_SERVICE', 'V5_SATELLITE_FINAL_BLOCKED_SERVICE', { fixtureState: 'degraded', scope: true, aoi: true }),
  ...paired('MISSING_SCOPE', 'V5_SATELLITE_FINAL_MISSING_SCOPE'),
  { id: 'OPTIONAL_FIELD_SELECTED_1440', kind: 'OPTIONAL_FIELD_SELECTED', file: 'V5_SATELLITE_FINAL_OPTIONAL_FIELD_SELECTED_1440.png', width: 1440, height: 900, scope: true, selectField: true, aoi: true, check: true },
]

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function selectScope(page, selectField = false) {
  const selects = page.locator('.context-selector select')
  await selects.nth(0).selectOption('farm_visual_001')
  if (selectField) await selects.nth(1).selectOption('field_visual_001')
  await selects.nth(2).selectOption('season_visual_001')
}

async function configure(page, scenario) {
  if (scenario.scope) await selectScope(page, scenario.selectField)
  if (scenario.aoi) await page.getByRole('checkbox', { name: /已确认真实 AOI/ }).check()
  if (scenario.mode === 'USER_RANGE') {
    await page.getByRole('radio', { name: /自定义范围/ }).click()
    await page.locator('input[name="min_rate_kg_per_mu"]').fill(scenario.minimum)
    await page.locator('input[name="max_rate_kg_per_mu"]').fill(scenario.maximum)
  }
  if (scenario.check) {
    await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
    await page.getByRole('button', { name: '生成追肥处方', exact: true }).waitFor({ state: 'visible', timeout: 15000 })
  }
  if (scenario.kind === 'BLOCKED_SERVICE') await page.getByText('卫星追肥服务暂不可用', { exact: false }).first().waitFor({ state: 'visible', timeout: 15000 })
  if (scenario.kind === 'USER_RANGE_INVALID') await page.getByRole('alert').filter({ hasText: '最低用量不能高于最高用量' }).waitFor({ state: 'visible', timeout: 15000 })
  await settle(page)
}

async function focusAndMotionAudit(page) {
  const firstStage = page.locator('.professional-stage-awareness button').first()
  await firstStage.focus()
  const stageFocusVisible = await firstStage.evaluate(element => {
    const style = getComputedStyle(element)
    return parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none'
  })
  await page.evaluate(() => {
    window.__satelliteScrollBehavior = null
    window.__satelliteOriginalScrollIntoView = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function (options) { window.__satelliteScrollBehavior = options?.behavior || null }
  })
  await firstStage.click()
  const reducedMotionBehavior = await page.evaluate(() => {
    const behavior = window.__satelliteScrollBehavior
    Element.prototype.scrollIntoView = window.__satelliteOriginalScrollIntoView
    return behavior
  })
  return { stageFocusVisible, reducedMotionBehavior }
}

async function positionForScreenshot(page, scenario) {
  await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
  await settle(page)
  if (scenario.width !== 390) return
  if (scenario.kind === 'READY_AUTO') {
    await page.screenshot({ path: path.join(screenshotRoot, 'V5_SATELLITE_FINAL_READY_AUTO_390_TOP.png'), animations: 'disabled' })
  }
  if (scenario.kind === 'AOI_UNCONFIRMED') {
    await page.locator('#satellite-stage-input').scrollIntoViewIfNeeded()
  } else if (scenario.kind === 'MISSING_SCOPE') {
    await page.locator('#satellite-stage-scope').scrollIntoViewIfNeeded()
  } else {
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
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
    const query = new URLSearchParams({ route: '/expert/satellite' })
    if (scenario.fixtureState) query.set('fixtureState', scenario.fixtureState)
    const url = `${origin}/?${query}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('.satellite-workspace[data-tool-specialization="satellite"]').waitFor({ state: 'visible', timeout: 30000 })
    await page.waitForFunction(() => document.querySelector('.professional-application-header__status .app-status')?.textContent?.trim() !== '正在检查服务')
    await configure(page, scenario)
    const motion = await focusAndMotionAudit(page)
    await positionForScreenshot(page, scenario)

    const evidence = await page.evaluate(({ id, kind, width, height }) => {
      const visible = selector => [...document.querySelectorAll(selector)].filter(element => {
        const style = getComputedStyle(element)
        const box = element.getBoundingClientRect()
        return style.display !== 'none' && style.visibility !== 'hidden' && box.width > 0 && box.height > 0
      })
      const dimensions = selector => visible(selector).map(element => {
        const box = element.getBoundingClientRect()
        return { width: box.width, height: box.height, top: box.top, left: box.left, right: box.right, bottom: box.bottom }
      })
      const currentStage = document.querySelector('.professional-stage-awareness [aria-current="step"]')
      const buttons = visible('.submit-area button')
      const check = buttons.find(element => element.textContent?.trim() === '检查分析条件')
      const facts = dimensions('.satellite-source__facts > div')
      const radios = visible('.standard-parameters [role="radio"]')
      const rangeGroup = document.querySelector('.standard-parameters__range')
      const aoi = document.querySelector('.aoi-input input[type="checkbox"]')
      const text = document.body.innerText
      return {
        id,
        kind,
        viewport: { width: innerWidth, height: innerHeight, expectedWidth: width, expectedHeight: height },
        route: document.body.dataset.visualRoute,
        toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
        horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
        documentWidth: document.documentElement.scrollWidth,
        workbenchWidth: document.querySelector('.professional-tool--workbench')?.getBoundingClientRect().width || 0,
        globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
        secondSidebarCount: document.querySelectorAll('.satellite-workspace aside, .satellite-workspace [class*="local-rail"]').length,
        permanentRightRailCount: document.querySelectorAll('.app-shell__context').length,
        marketingHeroCount: document.querySelectorAll('.hero, [class*="marketing-hero"], .tool-header').length,
        stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
        currentStageCount: document.querySelectorAll('.professional-stage-awareness [aria-current="step"]').length,
        currentStageText: currentStage?.textContent?.replace(/\s+/g, ' ').trim() || '',
        currentStageComplete: Boolean(currentStage?.closest('li')?.classList.contains('is-complete')),
        stageTargets: dimensions('.professional-stage-awareness button'),
        selectedValues: visible('.context-selector select').map(element => element.value),
        labelledSelectCount: visible('.context-selector select').filter(element => element.labels?.length).length,
        selectTargets: dimensions('.context-selector .app-select-wrap'),
        fieldRequired: Boolean(visible('.context-selector select')[1]?.required),
        fieldOptionText: [...(visible('.context-selector select')[1]?.options || [])].map(option => option.textContent?.trim()),
        aoiChecked: Boolean(aoi?.checked),
        aoiLabelTargets: dimensions('.aoi-input label'),
        factText: visible('.satellite-source__facts > div').map(element => element.textContent?.replace(/\s+/g, ' ').trim()),
        factTargets: facts,
        factRows: new Set(facts.map(item => Math.round(item.top))).size,
        selectedDoseMode: radios.find(element => element.getAttribute('aria-checked') === 'true')?.textContent?.replace(/\s+/g, ' ').trim() || '',
        radioTargets: dimensions('.standard-parameters [role="radio"]'),
        rangeInputNames: visible('.standard-parameters__range input').map(element => element.getAttribute('name')),
        rangeInputValues: visible('.standard-parameters__range input').map(element => element.value),
        rangeInputTargets: dimensions('.standard-parameters__range .app-input-wrap'),
        rangeInvalid: rangeGroup?.getAttribute('aria-invalid') || '',
        unitText: visible('.standard-parameters__unit').map(element => element.textContent?.trim()),
        validationText: document.querySelector('.standard-parameters__validation')?.textContent?.replace(/\s+/g, ' ').trim() || '',
        actionLabels: buttons.map(element => element.textContent?.trim()),
        actionTargets: dimensions('.submit-area button'),
        primaryActionPresent: buttons.some(element => element.textContent?.trim() === '生成追肥处方'),
        checkDisabled: check?.disabled ?? null,
        checkNativeDisabled: check?.matches(':disabled') ?? null,
        executionTitle: document.querySelector('.submit-area h2')?.textContent?.trim() || '',
        serviceText: document.querySelector('.professional-application-header__status')?.textContent?.replace(/\s+/g, ' ').trim() || '',
        mapCount: document.querySelectorAll('.satellite-workspace canvas, .satellite-workspace .map, .satellite-workspace [class*="map-canvas"], .satellite-workspace [class*="gis"]').length,
        assetSelectorCount: document.querySelectorAll('.satellite-workspace .asset-selector').length,
        downloadActionCount: buttons.filter(element => /下载/.test(element.textContent || '')).length,
        fakeSceneMetadataPresent: /(?:云量|云覆盖率)\s*[:：]?\s*\d+%|传感器\s*[:：]\s*\S+|采集日期\s*[:：]\s*\d{4}-\d{2}-\d{2}|STAC\s*(?:ID|标识|编号)\s*[:：]/i.test(text),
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
        bottomNavOcclusion: Boolean(execution && nav && execution.bottom > nav.top + 1 && execution.top < nav.bottom),
        lastContentScrollSafe: Boolean(execution && nav && execution.bottom <= nav.top + 1),
      }
    }, scenario.width)
    const mobileTargets = [...evidence.stageTargets, ...evidence.selectTargets, ...evidence.radioTargets, ...evidence.rangeInputTargets, ...evidence.aoiLabelTargets, ...evidence.actionTargets]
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
    }
  } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  const evidence = []
  for (const scenario of scenarios) evidence.push(await capture(browser, scenario))
  const byKind = kind => evidence.filter(item => item.kind === kind)
  const ready = byKind('READY_AUTO')
  const userRange = byKind('USER_RANGE')
  const invalid = byKind('USER_RANGE_INVALID')
  const aoiUnconfirmed = byKind('AOI_UNCONFIRMED')
  const blocked = byKind('BLOCKED_SERVICE')
  const missing = byKind('MISSING_SCOPE')
  const selectedField = byKind('OPTIONAL_FIELD_SELECTED')
  const assertions = {
    responsive: ready.length === 5 && ready.every(item => item.viewport.width === item.viewport.expectedWidth && item.viewport.height === item.viewport.expectedHeight && item.primaryActionPresent && item.currentStageText.includes('处方控制与执行')),
    wideLayout: ready.filter(item => item.viewport.width === 1920).every(item => item.workbenchWidth >= 1100 && item.workbenchWidth <= 1300),
    userRange: userRange.length === 2 && userRange.every(item => item.primaryActionPresent && item.selectedDoseMode.includes('自定义范围') && item.rangeInputNames.join('|') === 'min_rate_kg_per_mu|max_rate_kg_per_mu' && item.rangeInputValues.join('|') === '8|10' && item.unitText.join('|') === 'kg/亩|kg/亩'),
    validation: invalid.length === 2 && invalid.every(item => !item.primaryActionPresent && item.checkDisabled && item.rangeInvalid === 'true' && item.validationText.includes('最低用量不能高于最高用量')),
    aoiUnconfirmed: aoiUnconfirmed.length === 2 && aoiUnconfirmed.every(item => !item.aoiChecked && item.currentStageText.includes('空间输入') && !item.primaryActionPresent && item.checkDisabled && item.mapCount === 0),
    blockedService: blocked.length === 2 && blocked.every(item => item.aoiChecked && !item.primaryActionPresent && item.checkDisabled && /暂不可用/.test(`${item.serviceText} ${item.executionTitle}`)),
    missingScope: missing.length === 2 && missing.every(item => !item.selectedValues[2] && item.currentStageText.includes('生产范围') && !item.primaryActionPresent && item.checkDisabled && !item.fieldRequired),
    optionalField: ready.every(item => item.selectedValues[1] === '__no_field__' && item.fieldOptionText.includes('不限定田块') && !item.fieldRequired) && selectedField.length === 1 && selectedField[0].selectedValues[1] === 'field_visual_001' && selectedField[0].primaryActionPresent,
    stageSemantics: evidence.every(item => item.stageCount === 3 && item.currentStageCount === 1 && !item.currentStageComplete),
    responsiveSpatial: ready.filter(item => item.viewport.width === 768).every(item => item.factRows >= 2) && ready.filter(item => item.viewport.width === 390).every(item => item.factRows === 4) && evidence.every(item => item.factTargets.every(fact => fact.left >= 0 && fact.right <= item.viewport.width + 1)),
    structure: evidence.every(item => item.route === 'expert-satellite' && item.toolKey === 'satellite' && !item.horizontalOverflow && item.globalSidebarCount === 1 && item.secondSidebarCount === 0 && item.permanentRightRailCount === 0 && item.marketingHeroCount === 0),
    truthSafe: evidence.every(item => item.mapCount === 0 && item.assetSelectorCount === 0 && item.downloadActionCount === 0 && !item.fakeSceneMetadataPresent),
    accessibility: evidence.every(item => item.labelledSelectCount === 3 && item.reducedMotionBehavior === 'auto' && item.touchTargetsPass && !item.bottomNavOcclusion && item.lastContentScrollSafe && item.activeElement === 'BODY'),
    runtimeClean: evidence.every(item => item.consoleErrors.length === 0 && item.pageErrors.length === 0),
  }
  if (Object.values(assertions).some(value => !value)) throw new Error(`Satellite finalization assertions failed: ${JSON.stringify({ assertions, evidence }, null, 2)}`)
  const result = {
    generatedAt: new Date().toISOString(),
    authoritativeStageCount: 3,
    authoritativeStageModel: '01 生产范围 -> 02 空间输入 -> 03 处方控制与执行',
    aoiUnconfirmedVisualFixture: 'PASS',
    missingScopeVisualFixture: 'PASS',
    runningVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
    resultVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
    gisVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED',
    downloadVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED',
    assertions,
    evidence,
  }
  await writeFile(path.join(runtimeRoot, 'SATELLITE_FINALIZATION_BROWSER_EVIDENCE.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
  await writeFile(path.join(screenshotRoot, 'V5_SATELLITE_FINAL_SCREENSHOT_MANIFEST.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
  console.log(`V5_SATELLITE_FINALIZATION_CAPTURE=PASS scenarios=${evidence.length}`)
} finally { await browser.close() }
