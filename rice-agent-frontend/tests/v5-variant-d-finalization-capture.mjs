/** TEST ONLY: responsive/state evidence for the real V5 Variant D production component. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_D_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_D_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_D_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_VARIANT_D_FINALIZATION_runtime')
const screenshotRoot = path.join(artifactRoot, 'visual', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(screenshotRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const rgbRoute = '/expert/rgb'
const scenarios = [
  ['V5_D_RGB_READY_AUTO_1920.png', 1920, 1080, rgbRoute, 'READY_AUTO'],
  ['V5_D_RGB_READY_AUTO_1440.png', 1440, 900, rgbRoute, 'READY_AUTO'],
  ['V5_D_RGB_READY_AUTO_1024.png', 1024, 768, rgbRoute, 'READY_AUTO'],
  ['V5_D_RGB_READY_AUTO_768.png', 768, 1024, rgbRoute, 'READY_AUTO'],
  ['V5_D_RGB_READY_AUTO_390.png', 390, 844, rgbRoute, 'READY_AUTO'],
  ['V5_D_RGB_USER_RANGE_1440.png', 1440, 900, rgbRoute, 'USER_RANGE'],
  ['V5_D_RGB_USER_RANGE_390.png', 390, 844, rgbRoute, 'USER_RANGE'],
  ['V5_D_RGB_USER_RANGE_INVALID_1440.png', 1440, 900, rgbRoute, 'USER_RANGE_INVALID'],
  ['V5_D_RGB_USER_RANGE_INVALID_390.png', 390, 844, rgbRoute, 'USER_RANGE_INVALID'],
  ['V5_D_M3M_FAIL_CLOSED_1440.png', 1440, 900, '/expert/multispectral', 'M3M_FAIL_CLOSED'],
  ['V5_D_M3M_FAIL_CLOSED_390.png', 390, 844, '/expert/multispectral', 'M3M_FAIL_CLOSED'],
].map(([file, width, height, route, state]) => ({ file, width, height, route, state }))

async function selectContext(page) {
  const selects = page.locator('.context-selector select')
  await selects.nth(0).selectOption('farm_visual_001')
  await selects.nth(1).selectOption('field_visual_001')
  await selects.nth(2).selectOption('season_visual_001')
}

async function prepare(page, scenario) {
  await selectContext(page)
  if (scenario.state === 'M3M_FAIL_CLOSED') {
    await page.locator('.asset-selector select').selectOption('asset_visual_m3m001')
    await page.getByText('需要确认波段信息', { exact: false }).filter({ visible: true }).first().waitFor({ state: 'visible' })
    return
  }
  await page.locator('.asset-selector select').selectOption('asset_visual_rgb001')
  if (scenario.state !== 'READY_AUTO') {
    await page.locator('.standard-parameters__mode button').filter({ hasText: '自定义范围' }).click()
    await page.locator('input[name="min_rate_kg_per_mu"]').fill(scenario.state === 'USER_RANGE_INVALID' ? '12' : '6')
    await page.locator('input[name="max_rate_kg_per_mu"]').fill(scenario.state === 'USER_RANGE_INVALID' ? '8' : '10')
  }
  if (scenario.state !== 'USER_RANGE_INVALID') {
    await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
    await page.getByText('已就绪，可执行', { exact: true }).waitFor({ state: 'visible' })
  } else {
    await page.locator('.standard-parameters__validation').filter({ hasText: '最低用量不能高于最高用量。' }).waitFor({ state: 'visible' })
  }
}

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function audit(page, scenario) {
  const reducedMotionBehavior = scenario.route === rgbRoute
    ? await (async () => {
        await page.evaluate(() => {
          window.__v5ScrollBehavior = null
          window.__v5OriginalScrollIntoView = Element.prototype.scrollIntoView
          Element.prototype.scrollIntoView = function (options) { window.__v5ScrollBehavior = options?.behavior || null }
        })
        await page.locator('.professional-stage-awareness button').first().click()
        return page.evaluate(() => {
          const behavior = window.__v5ScrollBehavior
          Element.prototype.scrollIntoView = window.__v5OriginalScrollIntoView
          return behavior
        })
      })()
    : 'not-applicable'

  await page.evaluate(() => { if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
  if (scenario.state === 'READY_AUTO') await page.evaluate(() => window.scrollTo(0, 0))
  else if (scenario.route === rgbRoute) await page.locator('#professional-stage-parameters').evaluate(element => element.scrollIntoView({ behavior: 'auto', block: 'start' }))
  await settle(page)

  const defaultAudit = await page.evaluate(({ width, state }) => {
    const rect = selector => document.querySelector(selector)?.getBoundingClientRect().toJSON() || null
    const dimensions = selector => [...document.querySelectorAll(selector)].filter(element => {
      const box = element.getBoundingClientRect()
      return box.width > 0 && box.height > 0
    }).map(element => {
      const box = element.getBoundingClientRect()
      return { width: box.width, height: box.height }
    })
    const actionLabels = [...document.querySelectorAll('.submit-area button')].map(element => element.textContent?.trim())
    const active = document.activeElement
    return {
      viewport: { width: innerWidth, height: innerHeight },
      toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
      globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
      persistentContextRailCount: document.querySelectorAll('.app-shell__context').length,
      secondSidebarCount: document.querySelectorAll('.professional-tool--workbench aside, .professional-tool--workbench [class*="local-rail"]').length,
      horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
      currentStageCount: document.querySelectorAll('.professional-stage-awareness li.is-current').length,
      completeStageCount: document.querySelectorAll('.professional-stage-awareness li.is-complete').length,
      currentCompleteOverlap: document.querySelectorAll('.professional-stage-awareness li.is-current.is-complete').length,
      stageLabels: [...document.querySelectorAll('.professional-stage-awareness button')].map(element => element.getAttribute('aria-label')),
      radioCount: document.querySelectorAll('.standard-parameters__mode [role="radio"]').length,
      checkedRadioCount: document.querySelectorAll('.standard-parameters__mode [role="radio"][aria-checked="true"]').length,
      tabbableRadioCount: document.querySelectorAll('.standard-parameters__mode [role="radio"][tabindex="0"]').length,
      rangeInputNames: [...document.querySelectorAll('.standard-parameters__range input')].map(element => element.getAttribute('name')),
      labelledRangeInputs: [...document.querySelectorAll('.standard-parameters__range input')].filter(element => element.labels?.length).length,
      rangeGroupInvalid: document.querySelector('.standard-parameters__range')?.getAttribute('aria-invalid') || null,
      validationText: document.querySelector('.standard-parameters__validation')?.textContent?.trim() || '',
      actionLabels,
      primaryActionPresent: actionLabels.includes('生成追肥处方'),
      eligibilityCheckDisabled: document.querySelector('.submit-area button')?.disabled ?? null,
      defaultFocusTag: active?.tagName || '',
      defaultFocusClass: active instanceof HTMLElement ? active.className : '',
      stageTargets: dimensions('.professional-stage-awareness button'),
      radioTargets: dimensions('.standard-parameters__mode button'),
      actionTargets: dimensions('.submit-area button'),
      applicationHeader: rect('.professional-application-header'),
      workbench: rect('.professional-workbench'),
      executionBar: rect('.submit-area--execution-bar'),
      bottomNavigation: width <= 768 ? rect('.global-sidebar') : null,
      state,
    }
  }, { width: scenario.width, state: scenario.state })

  let focusVisible = 'not-applicable'
  if (scenario.route === rgbRoute) {
    const stage = page.locator('.professional-stage-awareness button').first()
    await stage.focus()
    focusVisible = await stage.evaluate(element => {
      const style = getComputedStyle(element)
      return parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none'
    })
    await page.evaluate(() => { if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
  }

  if (scenario.state === 'READY_AUTO') await page.evaluate(() => window.scrollTo(0, 0))
  else if (scenario.route === rgbRoute) await page.locator('#professional-stage-parameters').evaluate(element => element.scrollIntoView({ behavior: 'auto', block: 'start' }))
  await settle(page)

  const pixels = await page.screenshot({ path: path.join(screenshotRoot, scenario.file), animations: 'disabled' })
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
  await settle(page)
  const scrollSafety = await page.evaluate(width => {
    if (width > 768) return { bottomNavOcclusion: false, lastContentScrollSafe: true }
    const execution = document.querySelector('.submit-area')?.getBoundingClientRect()
    const nav = document.querySelector('.global-sidebar')?.getBoundingClientRect()
    return {
      bottomNavOcclusion: Boolean(execution && nav && execution.bottom > nav.top && execution.top < nav.bottom),
      lastContentScrollSafe: Boolean(execution && nav && execution.bottom <= nav.top),
    }
  }, scenario.width)

  const mobileTargets = [...defaultAudit.stageTargets, ...defaultAudit.radioTargets, ...defaultAudit.actionTargets]
  const touchTargetsPass = scenario.state === 'M3M_FAIL_CLOSED' || scenario.width > 768 || mobileTargets.every(target => target.width >= 44 && target.height >= 44)
  return {
    ...defaultAudit,
    ...scrollSafety,
    touchTargetsPass,
    focusVisible,
    reducedMotionBehavior,
    sha256: createHash('sha256').update(pixels).digest('hex'),
  }
}

function validate(evidence, scenario, errors) {
  const common = evidence.viewport.width === scenario.width
    && evidence.viewport.height === scenario.height
    && evidence.globalSidebarCount === 1
    && !evidence.horizontalOverflow
    && !evidence.bottomNavOcclusion
    && evidence.lastContentScrollSafe
    && evidence.touchTargetsPass
    && evidence.defaultFocusTag === 'BODY'
    && errors.console.length === 0
    && errors.page.length === 0
  if (!common) return false
  if (scenario.state === 'M3M_FAIL_CLOSED') return !evidence.primaryActionPresent && evidence.eligibilityCheckDisabled === true
  const stagePass = evidence.toolKey === 'rgb'
    && evidence.secondSidebarCount === 0
    && evidence.persistentContextRailCount === 0
    && evidence.stageCount === 3
    && evidence.currentStageCount === 1
    && evidence.currentCompleteOverlap === 0
    && evidence.radioCount === 2
    && evidence.checkedRadioCount === 1
    && evidence.tabbableRadioCount === 1
    && evidence.focusVisible === true
    && evidence.reducedMotionBehavior === 'auto'
  if (!stagePass) return false
  if (scenario.state === 'USER_RANGE_INVALID') {
    return evidence.rangeGroupInvalid === 'true'
      && evidence.validationText === '最低用量不能高于最高用量。'
      && !evidence.primaryActionPresent
      && evidence.eligibilityCheckDisabled === true
  }
  if (scenario.state === 'USER_RANGE') {
    return evidence.rangeInputNames.join(',') === 'min_rate_kg_per_mu,max_rate_kg_per_mu'
      && evidence.labelledRangeInputs === 2
      && evidence.primaryActionPresent
  }
  return evidence.completeStageCount === 2 && evidence.primaryActionPresent
}

const browser = await chromium.launch({ headless: true })
const manifest = []
try {
  for (const scenario of scenarios) {
    const context = await browser.newContext({ viewport: { width: scenario.width, height: scenario.height }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
    const page = await context.newPage()
    const errors = { console: [], page: [] }
    page.on('console', message => { if (message.type() === 'error') errors.console.push(message.text()) })
    page.on('pageerror', error => errors.page.push(error.message))
    try {
      await page.goto(`${origin}/?route=${encodeURIComponent(scenario.route)}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
      await page.locator('.professional-tool').waitFor({ state: 'visible', timeout: 30000 })
      await prepare(page, scenario)
      await settle(page)
      const evidence = await audit(page, scenario)
      const pass = validate(evidence, scenario, errors)
      manifest.push({ ...scenario, source: 'real production component via isolated review runtime', pass, evidence, errors })
      if (!pass) throw new Error(`Capture audit failed: ${JSON.stringify({ scenario, evidence, errors })}`)
    } finally {
      await context.close()
    }
  }
} finally {
  await browser.close()
}

const result = {
  generatedAt: new Date().toISOString(),
  origin,
  runningSidecarVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
  resultHandoffVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
  scenarios: manifest,
}
await writeFile(path.join(runtimeRoot, 'browser-evidence.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
await writeFile(path.join(screenshotRoot, 'V5_D_SCREENSHOT_MANIFEST.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
console.log(`V5_D_FINALIZATION_CAPTURE=PASS scenarios=${manifest.length}`)
