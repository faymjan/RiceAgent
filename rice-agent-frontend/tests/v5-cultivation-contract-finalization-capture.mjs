/** TEST_ONLY_STRESS_FIXTURE: responsive/state/scale evidence for the accepted Cultivation contract. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.CULTIVATION_FINALIZATION_ORIGIN || 'http://127.0.0.1:58257'
const artifactRoot = process.env.CULTIVATION_FINALIZATION_ARTIFACT_ROOT
  ? path.resolve(process.env.CULTIVATION_FINALIZATION_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_CULTIVATION_CONTRACT_FINALIZATION_runtime')
const visualRoot = path.join(artifactRoot, 'visual')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(visualRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const viewports = [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]]
const scenarios = [
  ...viewports.map(([width, height]) => ({ id: `SINGLE_READY_${width}`, kind: 'SINGLE_READY', width, height, mode: 'SINGLE_FIELD', fixtureState: 'cultivation-single-ready', fieldCount: 1, ready: 1, blocked: 0, file: `CULTIVATION_REOPEN_FINAL_SINGLE_READY_${width}.png` })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `SINGLE_BLOCKED_${width}`, kind: 'SINGLE_BLOCKED', width, height, mode: 'SINGLE_FIELD', fixtureState: 'cultivation-single-blocked', fieldCount: 1, ready: 0, blocked: 1, file: `CULTIVATION_REOPEN_FINAL_SINGLE_BLOCKED_${width}.png` })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `MULTI_READY_${width}`, kind: 'MULTI_READY', width, height, mode: 'MULTI_FIELD', fixtureState: 'cultivation-multi-ready', fieldCount: 3, ready: 3, blocked: 0, file: `CULTIVATION_REOPEN_FINAL_MULTI_READY_${width}.png` })),
  ...[[1440, 900], [390, 844]].map(([width, height]) => ({ id: `MULTI_BLOCKED_${width}`, kind: 'MULTI_BLOCKED', width, height, mode: 'MULTI_FIELD', fixtureState: 'cultivation-multi-blocked', fieldCount: 3, ready: 2, blocked: 1, focusBlocked: true, file: `CULTIVATION_REOPEN_FINAL_MULTI_BLOCKED_${width}.png` })),
  { id: 'SCALE_READY_1440', kind: 'SCALE_READY', width: 1440, height: 900, mode: 'MULTI_FIELD', fixtureState: 'cultivation-scale-ready', fieldCount: 12, ready: 12, blocked: 0, file: 'CULTIVATION_REOPEN_FINAL_SCALE_READY_12_1440.png' },
  { id: 'SCALE_BLOCKED_1440', kind: 'SCALE_BLOCKED', width: 1440, height: 900, mode: 'MULTI_FIELD', fixtureState: 'cultivation-scale-blocked', fieldCount: 12, ready: 9, blocked: 3, focusBlocked: true, file: 'CULTIVATION_REOPEN_FINAL_SCALE_BLOCKED_12_1440.png' },
  { id: 'SCALE_READY_390', kind: 'SCALE_READY', width: 390, height: 844, mode: 'MULTI_FIELD', fixtureState: 'cultivation-scale-ready', fieldCount: 12, ready: 12, blocked: 0, file: 'CULTIVATION_REOPEN_FINAL_SCALE_READY_12_390.png' },
]

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function openScenario(page, fixtureState) {
  const query = new URLSearchParams({ route: '/expert/cultivation', fixtureState })
  await page.goto(`${origin}/?${query}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
  await page.locator('.professional-workbench[data-visual-ready]').waitFor({ state: 'visible', timeout: 30000 })
  await page.waitForFunction(() => document.querySelector('.professional-application-header__status .app-status')?.textContent?.trim() !== '正在检查服务')
}

async function selectFields(page, count) {
  for (let index = 0; index < count; index += 1) {
    await page.locator('.cultivation-field-options button').nth(index).click()
    await page.waitForFunction(expected => document.querySelectorAll('.cultivation-field-options button[aria-checked="true"]').length === expected, index + 1)
  }
}

async function prepare(page, scenario) {
  const controls = page.locator('.cultivation-control select')
  await controls.nth(0).selectOption('farm_visual_001')
  if (scenario.mode === 'MULTI_FIELD') await page.getByRole('radio', { name: '多田块', exact: true }).click()
  await selectFields(page, scenario.fieldCount)
  await controls.nth(1).selectOption('season_visual_001')
  await page.waitForFunction(expected => document.querySelectorAll('.cultivation-field-row').length === expected, scenario.fieldCount)
  for (const [index, value] of ['650', '98', '92', '88', '27.5', '24'].entries()) {
    await page.locator('.cultivation-control--number input').nth(index).fill(value)
  }
  await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
  await page.locator('.cultivation-preflight dl').waitFor({ state: 'visible' })
  await settle(page)
}

async function pageMetrics(page, scenario) {
  return page.evaluate(({ width, mode }) => {
    const visible = selector => [...document.querySelectorAll(selector)].filter(element => {
      const box = element.getBoundingClientRect()
      return box.width > 0 && box.height > 0
    })
    const root = document.querySelector('.cultivation-workspace')
    const text = root?.textContent?.replace(/\s+/g, ' ').trim() || ''
    const stage = document.querySelector('.professional-stage-awareness')
    const targets = visible('.cultivation-mode button, .cultivation-field-options button, .cultivation-readiness-filter button:not(:disabled), .cultivation-field-row__details, .cultivation-field-row__remove, .cultivation-sample-select select, .cultivation-control select, .cultivation-control input, .submit-area button')
      .map(element => { const box = element.getBoundingClientRect(); return { label: element.textContent?.replace(/\s+/g, ' ').trim() || element.tagName, width: box.width, height: box.height } })
    return {
      viewport: { width: innerWidth, height: innerHeight },
      documentWidth: document.documentElement.scrollWidth,
      horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      stageOverflow: Boolean(stage && stage.scrollWidth > stage.clientWidth + 1),
      stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
      globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
      secondSidebarCount: document.querySelectorAll('.professional-tool-workspace aside, .professional-tool-workspace [class*="local-rail"]').length,
      rightRailCount: document.querySelectorAll('.app-shell__context').length,
      rowCount: document.querySelectorAll('.cultivation-field-row').length,
      blockedRowCount: document.querySelectorAll('.cultivation-field-row.is-blocked').length,
      factGroupCount: document.querySelectorAll('.cultivation-sample-facts').length,
      selectorCount: document.querySelectorAll('.cultivation-sample-select select').length,
      summary: document.querySelector('.cultivation-readiness-summary')?.textContent?.replace(/\s+/g, ' ').trim() || '',
      currentStage: document.querySelector('.professional-stage-awareness [aria-current="step"]')?.textContent?.replace(/\s+/g, ' ').trim() || '',
      primaryAction: visible('.submit-area button').some(element => element.textContent?.trim() === '生成栽培方案'),
      rawEnglishCopy: text.match(/\b(?:Selected|Ready|Blocked|Batch)\b/g) || [],
      engineeringJargon: text.match(/\b(?:server|field|binding|child)\b|algorithm input|服务器|服务端|[A-Z][A-Z_]{3,}/g) || [],
      tableCount: root?.querySelectorAll('table').length || 0,
      defaultFocusTag: document.activeElement?.tagName || '',
      touchTargetsPass: width > 768 || targets.every(target => target.width >= 44 && target.height >= 44),
      touchTargetFailures: width > 768 ? [] : targets.filter(target => target.width < 44 || target.height < 44),
      mode,
    }
  }, { width: scenario.width, mode: scenario.mode })
}

async function scrollSafety(page, width) {
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
  await settle(page)
  return page.evaluate(viewportWidth => {
    if (viewportWidth > 768) return { bottomNavOcclusion: false, lastContentScrollSafe: true }
    const execution = document.querySelector('.submit-area')?.getBoundingClientRect()
    const nav = document.querySelector('.global-sidebar')?.getBoundingClientRect()
    return {
      bottomNavOcclusion: Boolean(execution && nav && execution.bottom > nav.top + 1 && execution.top < nav.bottom),
      lastContentScrollSafe: Boolean(execution && nav && execution.bottom <= nav.top + 1),
    }
  }, width)
}

async function capture(browser, scenario) {
  const context = await browser.newContext({ viewport: { width: scenario.width, height: scenario.height }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const errors = { console: [], page: [] }
  page.on('console', message => { if (message.type() === 'error') errors.console.push(message.text()) })
  page.on('pageerror', error => errors.page.push(error.message))
  try {
    await openScenario(page, scenario.fixtureState)
    await prepare(page, scenario)
    const defaultFactGroups = await page.locator('.cultivation-sample-facts').count()
    let progressiveDetail = null
    if (scenario.mode === 'MULTI_FIELD') {
      await page.getByRole('button', { name: '查看详情', exact: true }).first().click()
      progressiveDetail = { expandedFacts: await page.locator('.cultivation-sample-facts').count(), expandedRows: await page.locator('.cultivation-field-row.is-expanded').count() }
      await page.getByRole('button', { name: '收起详情', exact: true }).first().click()
    }
    if (scenario.focusBlocked) await page.getByRole('button', { name: `待补齐 ${scenario.blocked}`, exact: true }).click()
    await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
    await settle(page)
    const metrics = await pageMetrics(page, scenario)
    const pixels = await page.screenshot({ path: path.join(visualRoot, scenario.file), fullPage: true, animations: 'disabled' })
    const safety = await scrollSafety(page, scenario.width)
    const requests = await page.evaluate(() => {
      const all = window.__cultivationContractRequests || []
      const recommend = [...all].reverse().find(item => item.url.includes('/recommend')) || null
      return { recommend, createCount: all.filter(item => item.url.includes('/create-task')).length }
    })
    return { ...scenario, defaultFactGroups, progressiveDetail, metrics, safety, requests, errors, sha256: createHash('sha256').update(pixels).digest('hex') }
  } finally { await context.close() }
}

async function captureHundredFieldSelector(browser) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  try {
    await openScenario(page, 'cultivation-scale-100')
    await page.locator('.cultivation-control select').nth(0).selectOption('farm_visual_001')
    await page.getByRole('radio', { name: '多田块', exact: true }).click()
    await page.getByRole('button', { name: '查看或管理田块', exact: true }).click()
    await page.waitForFunction(() => document.querySelectorAll('.cultivation-field-options button').length === 100)
    for (let index = 0; index < 100; index += 1) {
      await page.locator('.cultivation-field-options button').nth(index).click()
    }
    await page.waitForFunction(() => document.querySelectorAll('.cultivation-field-options button[aria-checked="true"]').length === 100)
    const expandedSelectedCount = await page.locator('.cultivation-field-options button[aria-checked="true"]').count()
    await page.getByRole('button', { name: '完成选择', exact: true }).click()
    await page.waitForFunction(() => document.querySelectorAll('.cultivation-field-options button').length === 12)
    await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
    await settle(page)
    const metrics = await page.evaluate(() => ({
      fixture: document.body.dataset.testOnlyStressFixture,
      selectedCount: document.querySelectorAll('.cultivation-field-options button[aria-checked="true"]').length,
      visibleOptionCount: document.querySelectorAll('.cultivation-field-options button').length,
      totalSelectedText: document.querySelector('.cultivation-field-picker__heading b')?.textContent?.replace(/\s+/g, ' ').trim(),
      disclosureText: document.querySelector('.cultivation-field-picker__disclosure')?.textContent?.replace(/\s+/g, ' ').trim(),
      disclosureExpanded: document.querySelector('.cultivation-field-picker__disclosure button')?.getAttribute('aria-expanded'),
      readinessRowCountBeforeSeason: document.querySelectorAll('.cultivation-field-row').length,
      horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      defaultFocusTag: document.activeElement?.tagName || '',
    }))
    const file = 'CULTIVATION_REOPEN_FINAL_SELECTION_100_COLLAPSED_1440.png'
    const pixels = await page.screenshot({ path: path.join(visualRoot, file), animations: 'disabled' })
    return { file, expandedSelectedCount, metrics, sha256: createHash('sha256').update(pixels).digest('hex') }
  } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  const evidence = []
  for (const scenario of scenarios) {
    console.log(`CAPTURING ${scenario.id}`)
    evidence.push(await capture(browser, scenario))
  }
  const hundredFieldSelector = await captureHundredFieldSelector(browser)
  for (const item of evidence) {
    assert.equal(item.metrics.viewport.width, item.width)
    assert.equal(item.metrics.viewport.height, item.height)
    assert.equal(item.metrics.horizontalOverflow, false, `${item.id}: document overflow`)
    assert.equal(item.metrics.stageOverflow, false, `${item.id}: stage overflow`)
    assert.equal(item.metrics.stageCount, 5, `${item.id}: stages`)
    assert.equal(item.metrics.globalSidebarCount, 1, `${item.id}: global navigation`)
    assert.equal(item.metrics.secondSidebarCount, 0, `${item.id}: second sidebar`)
    assert.equal(item.metrics.rightRailCount, 0, `${item.id}: right rail`)
    assert.equal(item.metrics.tableCount, 0, `${item.id}: table wall`)
    assert.deepEqual(item.metrics.rawEnglishCopy, [], `${item.id}: English copy`)
    assert.deepEqual(item.metrics.engineeringJargon, [], `${item.id}: engineering copy`)
    assert.equal(item.metrics.defaultFocusTag, 'BODY', `${item.id}: default focus`)
    assert.equal(item.metrics.touchTargetsPass, true, `${item.id}: touch targets ${JSON.stringify(item.metrics.touchTargetFailures)}`)
    assert.equal(item.safety.bottomNavOcclusion, false, `${item.id}: nav occlusion`)
    assert.equal(item.safety.lastContentScrollSafe, true, `${item.id}: scroll safety`)
    assert.equal(item.requests.recommend.body.selected_fields.length, item.fieldCount, `${item.id}: selected payload`)
    assert.equal(item.requests.recommend.body.selected_fields.filter(row => row.effective_sampling_point_id).length, item.ready, `${item.id}: sample payload`)
    assert.equal(item.metrics.primaryAction, item.blocked === 0, `${item.id}: action boundary`)
    assert.match(item.metrics.summary, new RegExp(`已选择\\s*${item.fieldCount}`))
    assert.match(item.metrics.summary, new RegExp(`可计算\\s*${item.ready}`))
    assert.match(item.metrics.summary, new RegExp(`待补齐\\s*${item.blocked}`))
    if (item.mode === 'SINGLE_FIELD') assert.equal(item.defaultFactGroups, item.ready ? 1 : 0, `${item.id}: single detail`)
    else {
      assert.equal(item.defaultFactGroups, 0, `${item.id}: multi compact default`)
      assert.deepEqual(item.progressiveDetail, { expandedFacts: 1, expandedRows: 1 }, `${item.id}: progressive detail`)
    }
    if (item.focusBlocked) {
      assert.equal(item.metrics.rowCount, item.blocked, `${item.id}: blocked focus rows`)
      assert.equal(item.metrics.blockedRowCount, item.blocked, `${item.id}: blocked focus exactness`)
    } else assert.equal(item.metrics.rowCount, item.fieldCount, `${item.id}: field rows`)
    assert.equal(item.errors.console.length, 0, `${item.id}: console errors`)
    assert.equal(item.errors.page.length, 0, `${item.id}: page errors`)
  }
  assert.equal(hundredFieldSelector.metrics.fixture, 'true')
  assert.equal(hundredFieldSelector.expandedSelectedCount, 100, 'expanded selector supports the contract maximum')
  assert.equal(hundredFieldSelector.metrics.selectedCount, 12, 'collapsed DOM shows only twelve selected chips')
  assert.equal(hundredFieldSelector.metrics.visibleOptionCount, 12)
  assert.match(hundredFieldSelector.metrics.totalSelectedText, /已选 100 个田块/)
  assert.match(hundredFieldSelector.metrics.disclosureText, /已选 100 个田块，当前仅展示前 12 个/)
  assert.equal(hundredFieldSelector.metrics.disclosureExpanded, 'false')
  assert.equal(hundredFieldSelector.metrics.readinessRowCountBeforeSeason, 0)
  assert.equal(hundredFieldSelector.metrics.horizontalOverflow, false)
  assert.equal(hundredFieldSelector.metrics.defaultFocusTag, 'BODY')
  await writeFile(path.join(runtimeRoot, 'CULTIVATION_REOPEN_FINAL_BROWSER_METRICS.json'), `${JSON.stringify({ gate: 'PASS', execution_visual_fixture: 'BLOCKED_SAFE_EXECUTION_FIXTURE_REQUIRED', scenarios: evidence, hundredFieldSelector }, null, 2)}\n`, 'utf8')
  console.log(`CULTIVATION_REOPEN_FINAL_CAPTURE=PASS scenarios=${evidence.length} selectionScale=100`)
} finally { await browser.close() }
