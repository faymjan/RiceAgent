/** TEST ONLY: M3M responsive/state finalization evidence from the real production component. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_M3M_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_M3M_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_M3M_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_M3M_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const screenshotRoot = path.join(artifactRoot, 'visual', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(screenshotRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const m3mRoute = '/expert/multispectral'
const rgbRoute = '/expert/rgb'
const scenarios = [
  ...[[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]].map(([width, height]) => ({ file: `V5_M3M_FINAL_AUTO_${width}.png`, width, height, route: m3mRoute, state: 'M3M_AUTO' })),
  { file: 'V5_M3M_FINAL_USER_RANGE_1440.png', width: 1440, height: 900, route: m3mRoute, state: 'M3M_USER_RANGE' },
  { file: 'V5_M3M_FINAL_USER_RANGE_390.png', width: 390, height: 844, route: m3mRoute, state: 'M3M_USER_RANGE' },
  { file: 'V5_M3M_FINAL_USER_RANGE_INVALID_1440.png', width: 1440, height: 900, route: m3mRoute, state: 'M3M_INVALID' },
  { file: 'V5_M3M_FINAL_USER_RANGE_INVALID_390.png', width: 390, height: 844, route: m3mRoute, state: 'M3M_INVALID' },
  { file: 'V5_M3M_FINAL_SERVICE_UNAVAILABLE_1440.png', width: 1440, height: 900, route: m3mRoute, state: 'M3M_SERVICE_UNAVAILABLE', fixtureState: 'degraded' },
  ...[[1920, 1080], [1440, 900], [390, 844]].map(([width, height]) => ({ file: `V5_M3M_FINAL_RGB_READY_AUTO_${width}.png`, width, height, route: rgbRoute, state: 'RGB_READY' })),
  { file: 'V5_M3M_FINAL_RGB_USER_RANGE_1440.png', width: 1440, height: 900, route: rgbRoute, state: 'RGB_USER_RANGE' },
  { file: 'V5_M3M_FINAL_RGB_USER_RANGE_390.png', width: 390, height: 844, route: rgbRoute, state: 'RGB_USER_RANGE' },
  { file: 'V5_M3M_FINAL_RGB_INVALID_1440.png', width: 1440, height: 900, route: rgbRoute, state: 'RGB_INVALID' },
  { file: 'V5_M3M_FINAL_RGB_INVALID_390.png', width: 390, height: 844, route: rgbRoute, state: 'RGB_INVALID' },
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

async function prepare(page, scenario) {
  await selectContext(page)
  const isM3m = scenario.route === m3mRoute
  await page.locator('.asset-selector select').selectOption(isM3m ? 'asset_visual_m3m001' : 'asset_visual_rgb001')
  if (isM3m) await page.locator('.m3m-qualification').waitFor({ state: 'visible' })

  if (scenario.state.includes('USER_RANGE') || scenario.state.includes('INVALID')) {
    await page.locator('.standard-parameters__mode button').filter({ hasText: '自定义范围' }).click()
    await page.locator('input[name="min_rate_kg_per_mu"]').fill(scenario.state.includes('INVALID') ? '12' : '6')
    await page.locator('input[name="max_rate_kg_per_mu"]').fill(scenario.state.includes('INVALID') ? '8' : '10')
  }
  if (scenario.state.startsWith('RGB_') && !scenario.state.includes('INVALID')) {
    await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
    await page.getByText('已就绪，可执行', { exact: true }).waitFor({ state: 'visible' })
  }
  if (scenario.state.includes('INVALID')) await page.locator('.standard-parameters__validation').waitFor({ state: 'visible' })
  await settle(page)
}

async function audit(page, scenario) {
  const stage = page.locator('.professional-stage-awareness button').first()
  await stage.focus()
  const stageFocusVisible = await stage.evaluate(element => {
    const style = getComputedStyle(element)
    return parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none'
  })
  await page.evaluate(() => {
    window.__m3mScrollBehavior = null
    window.__m3mOriginalScrollIntoView = Element.prototype.scrollIntoView
    Element.prototype.scrollIntoView = function (options) { window.__m3mScrollBehavior = options?.behavior || null }
  })
  await stage.click()
  const reducedMotionBehavior = await page.evaluate(() => {
    const behavior = window.__m3mScrollBehavior
    Element.prototype.scrollIntoView = window.__m3mOriginalScrollIntoView
    return behavior
  })

  const selectedRadio = page.locator('.standard-parameters__mode [role="radio"][tabindex="0"]')
  await selectedRadio.focus()
  const radioFocusVisible = await selectedRadio.evaluate(element => {
    const style = getComputedStyle(element)
    return parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none'
  })

  const disabledCheck = page.getByRole('button', { name: '检查分析条件', exact: true })
  const disabledBeforeHover = await disabledCheck.evaluate(element => {
    const style = getComputedStyle(element)
    return { backgroundColor: style.backgroundColor, borderColor: style.borderColor, color: style.color, cursor: style.cursor, boxShadow: style.boxShadow }
  })
  await disabledCheck.hover({ force: true })
  const disabledAfterHover = await disabledCheck.evaluate(element => {
    const style = getComputedStyle(element)
    return { backgroundColor: style.backgroundColor, borderColor: style.borderColor, color: style.color, cursor: style.cursor, boxShadow: style.boxShadow }
  })
  await page.evaluate(() => { if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })

  if (scenario.state.includes('USER_RANGE') || scenario.state.includes('INVALID')) {
    await page.locator('#professional-stage-parameters').evaluate(element => element.scrollIntoView({ behavior: 'auto', block: 'start' }))
  } else {
    await page.evaluate(() => window.scrollTo(0, 0))
  }
  await settle(page)

  const evidence = await page.evaluate(({ width, state }) => {
    const visible = selector => [...document.querySelectorAll(selector)].filter(element => {
      const box = element.getBoundingClientRect()
      return box.width > 0 && box.height > 0
    })
    const rect = selector => document.querySelector(selector)?.getBoundingClientRect().toJSON() || null
    const dimensions = selector => visible(selector).map(element => {
      const box = element.getBoundingClientRect()
      return { width: box.width, height: box.height }
    })
    const rgb = value => (value.match(/[\d.]+/g) || []).slice(0, 3).map(Number)
    const luminance = color => {
      const channels = rgb(color).map(value => value / 255).map(value => value <= .03928 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4)
      return .2126 * channels[0] + .7152 * channels[1] + .0722 * channels[2]
    }
    const contrast = (foreground, background) => {
      const a = luminance(foreground)
      const b = luminance(background)
      return (Math.max(a, b) + .05) / (Math.min(a, b) + .05)
    }
    const actionButtons = visible('.submit-area button')
    const check = actionButtons.find(element => element.textContent?.trim() === '检查分析条件')
    const checkStyle = check ? getComputedStyle(check) : null
    const qualificationFacts = visible('.m3m-qualification__facts > div')
    const active = document.activeElement
    return {
      viewport: { width: innerWidth, height: innerHeight },
      state,
      toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
      globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
      persistentContextRailCount: document.querySelectorAll('.app-shell__context').length,
      secondSidebarCount: document.querySelectorAll('.professional-tool--workbench aside, .professional-tool--workbench [class*="local-rail"]').length,
      marketingHeroCount: document.querySelectorAll('.hero, [class*="marketing-hero"]').length,
      horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
      stageLabels: visible('.professional-stage-awareness button').map(element => element.getAttribute('aria-label')),
      stageTargets: dimensions('.professional-stage-awareness button'),
      radioCount: document.querySelectorAll('.standard-parameters__mode [role="radio"]').length,
      checkedRadioCount: document.querySelectorAll('.standard-parameters__mode [role="radio"][aria-checked="true"]').length,
      tabbableRadioCount: document.querySelectorAll('.standard-parameters__mode [role="radio"][tabindex="0"]').length,
      radioTargets: dimensions('.standard-parameters__mode button'),
      rangeInputNames: visible('.standard-parameters__range input').map(element => element.getAttribute('name')),
      labelledRangeInputs: visible('.standard-parameters__range input').filter(element => element.labels?.length).length,
      rangeGroupInvalid: document.querySelector('.standard-parameters__range')?.getAttribute('aria-invalid') || null,
      rangeDescribedBy: document.querySelector('.standard-parameters__range')?.getAttribute('aria-describedby') || null,
      validationRole: document.querySelector('.standard-parameters__validation')?.getAttribute('role') || null,
      validationText: document.querySelector('.standard-parameters__validation')?.textContent?.trim() || '',
      actionLabels: actionButtons.map(element => element.textContent?.trim()),
      primaryActionPresent: actionButtons.some(element => element.textContent?.trim() === '生成追肥处方'),
      eligibilityCheckDisabled: check?.disabled ?? null,
      eligibilityCheckAriaDisabled: check?.getAttribute('aria-disabled') ?? null,
      eligibilityCheckCursor: checkStyle?.cursor || null,
      eligibilityCheckContrast: checkStyle ? contrast(checkStyle.color, checkStyle.backgroundColor) : null,
      actionTargets: dimensions('.submit-area button'),
      qualificationFactCount: qualificationFacts.length,
      qualificationFactText: qualificationFacts.map(element => element.textContent?.replace(/\s+/g, ' ').trim()),
      qualificationSummary: document.querySelector('.m3m-qualification h3')?.textContent?.trim() || '',
      qualificationDescription: document.querySelector('.m3m-qualification__summary p')?.textContent?.trim() || '',
      qualificationRect: rect('.m3m-qualification'),
      qualificationFactRects: dimensions('.m3m-qualification__facts > div'),
      headerStatus: document.querySelector('.professional-application-header__status')?.textContent?.replace(/\s+/g, ' ').trim() || '',
      executionTitle: document.querySelector('.submit-area h2')?.textContent?.trim() || '',
      defaultFocusTag: active?.tagName || '',
      defaultFocusClass: active instanceof HTMLElement ? active.className : '',
      workbench: rect('.professional-workbench'),
      executionBar: rect('.submit-area--execution-bar'),
      bottomNavigation: width <= 768 ? rect('.global-sidebar') : null,
    }
  }, { width: scenario.width, state: scenario.state })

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

  const mobileTargets = [...evidence.stageTargets, ...evidence.radioTargets, ...evidence.actionTargets]
  return {
    ...evidence,
    ...scrollSafety,
    stageFocusVisible,
    radioFocusVisible,
    reducedMotionBehavior,
    disabledHoverStable: JSON.stringify(disabledBeforeHover) === JSON.stringify(disabledAfterHover),
    disabledStyle: disabledBeforeHover,
    touchTargetsPass: scenario.width > 768 || mobileTargets.every(target => target.width >= 44 && target.height >= 44),
    sha256: createHash('sha256').update(pixels).digest('hex'),
  }
}

function validate(evidence, scenario, errors) {
  const common = evidence.viewport.width === scenario.width
    && evidence.viewport.height === scenario.height
    && evidence.globalSidebarCount === 1
    && evidence.persistentContextRailCount === 0
    && evidence.secondSidebarCount === 0
    && evidence.marketingHeroCount === 0
    && !evidence.horizontalOverflow
    && !evidence.bottomNavOcclusion
    && evidence.lastContentScrollSafe
    && evidence.touchTargetsPass
    && evidence.defaultFocusTag === 'BODY'
    && evidence.stageCount === 3
    && evidence.stageFocusVisible
    && evidence.radioFocusVisible
    && evidence.reducedMotionBehavior === 'auto'
    && evidence.radioCount === 2
    && evidence.checkedRadioCount === 1
    && evidence.tabbableRadioCount === 1
    && errors.console.length === 0
    && errors.page.length === 0
  if (!common) return false

  if (scenario.route === m3mRoute) {
    const failClosed = evidence.toolKey === 'multispectral'
      && evidence.qualificationFactCount === 4
      && evidence.qualificationFactText.join('|').includes('影像资产已选择')
      && evidence.qualificationFactText.join('|').includes('波段信息尚未确认')
      && evidence.qualificationFactText.join('|').includes('执行准备已阻断')
      && evidence.qualificationSummary === '影像已选择，但波段信息未可信确认'
      && !evidence.primaryActionPresent
      && evidence.eligibilityCheckDisabled === true
      && [null, 'true'].includes(evidence.eligibilityCheckAriaDisabled)
      && evidence.eligibilityCheckCursor === 'not-allowed'
      && evidence.eligibilityCheckContrast >= 4.5
      && evidence.disabledHoverStable
    if (!failClosed) return false
    if (scenario.state === 'M3M_SERVICE_UNAVAILABLE') return evidence.qualificationFactText.join('|').includes('模型服务暂不可用')
    if (!evidence.qualificationFactText.join('|').includes('模型服务服务正常')) return false
    if (scenario.state === 'M3M_USER_RANGE') return evidence.rangeInputNames.join(',') === 'min_rate_kg_per_mu,max_rate_kg_per_mu' && evidence.labelledRangeInputs === 2 && evidence.rangeGroupInvalid === null
    if (scenario.state === 'M3M_INVALID') return evidence.rangeGroupInvalid === 'true' && evidence.rangeDescribedBy === 'dose-range-validation' && evidence.validationRole === 'alert' && evidence.validationText === '最低用量不能高于最高用量。'
    return evidence.rangeInputNames.length === 0
  }

  if (evidence.toolKey !== 'rgb') return false
  if (scenario.state === 'RGB_INVALID') return evidence.rangeGroupInvalid === 'true' && evidence.validationText === '最低用量不能高于最高用量。' && !evidence.primaryActionPresent
  if (scenario.state === 'RGB_USER_RANGE') return evidence.rangeInputNames.join(',') === 'min_rate_kg_per_mu,max_rate_kg_per_mu' && evidence.labelledRangeInputs === 2 && evidence.primaryActionPresent
  return evidence.primaryActionPresent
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
      const fixtureSuffix = scenario.fixtureState ? `&fixtureState=${encodeURIComponent(scenario.fixtureState)}` : ''
      await page.goto(`${origin}/?route=${encodeURIComponent(scenario.route)}${fixtureSuffix}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
      await page.locator('.professional-tool').waitFor({ state: 'visible', timeout: 30000 })
      await prepare(page, scenario)
      const evidence = await audit(page, scenario)
      const pass = validate(evidence, scenario, errors)
      manifest.push({ ...scenario, source: 'real production component via isolated review runtime', pass, evidence, errors })
      if (!pass) throw new Error(`M3M finalization audit failed: ${JSON.stringify({ scenario, evidence, errors })}`)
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
  authoritativeStageCount: 3,
  authoritativeStageModel: '01 生产范围 -> 02 多光谱与资格 -> 03 处方控制',
  readyVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
  runningVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
  resultVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED',
  serviceUnavailableVisualFixture: 'PASS',
  scenarios: manifest,
}
await writeFile(path.join(runtimeRoot, 'browser-evidence.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
await writeFile(path.join(screenshotRoot, 'V5_M3M_FINAL_SCREENSHOT_MANIFEST.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
console.log(`V5_M3M_FINALIZATION_CAPTURE=PASS scenarios=${manifest.length}`)
