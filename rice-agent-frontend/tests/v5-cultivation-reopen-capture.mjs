/** TEST ONLY: 1440 Cultivation field-sampling/multi-field contract evidence. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_CULTIVATION_REOPEN_ORIGIN || 'http://127.0.0.1:58257'
const artifactRoot = process.env.V5_CULTIVATION_REOPEN_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_CULTIVATION_REOPEN_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_CULTIVATION_REOPEN_runtime')
const visualRoot = path.join(artifactRoot, 'visual')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(visualRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const scenarios = [
  { id: 'SINGLE_READY', fixtureState: 'cultivation-single-ready', mode: 'SINGLE_FIELD', fields: ['field_visual_001'], ready: 1, blocked: 0, file: 'V5_CULTIVATION_REOPEN_SINGLE_READY_1440.png' },
  { id: 'SINGLE_BLOCKED', fixtureState: 'cultivation-single-blocked', mode: 'SINGLE_FIELD', fields: ['field_visual_001'], ready: 0, blocked: 1, file: 'V5_CULTIVATION_REOPEN_SINGLE_BLOCKED_1440.png' },
  { id: 'MULTI_READY', fixtureState: 'cultivation-multi-ready', mode: 'MULTI_FIELD', fields: ['field_visual_001', 'field_visual_002'], ready: 2, blocked: 0, file: 'V5_CULTIVATION_REOPEN_MULTI_READY_1440.png' },
  { id: 'MULTI_BLOCKED', fixtureState: 'cultivation-multi-blocked', mode: 'MULTI_FIELD', fields: ['field_visual_001', 'field_visual_002'], ready: 1, blocked: 1, file: 'V5_CULTIVATION_REOPEN_MULTI_BLOCKED_1440.png', deselectBlocked: 'field_visual_002' },
]

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function chooseField(page, fieldId) {
  const button = page.locator(`.cultivation-field-options button`).filter({
    has: page.locator(`text=${fieldId === 'field_visual_001' ? 'E-01' : 'N-02'}`),
  })
  await button.click()
}

async function prepare(page, scenario) {
  const controls = page.locator('.cultivation-control select')
  await controls.nth(0).selectOption('farm_visual_001')
  if (scenario.mode === 'MULTI_FIELD') {
    await page.getByRole('radio', { name: '多田块', exact: true }).click()
  }
  for (const fieldId of scenario.fields) await chooseField(page, fieldId)
  await controls.nth(1).selectOption('season_visual_001')
  await page.locator('.cultivation-readiness-list .cultivation-field-row').first().waitFor({ state: 'visible' })
  await page.locator('.cultivation-control--number input').nth(0).fill('650')
  await page.locator('.cultivation-control--number input').nth(1).fill('98')
  await page.locator('.cultivation-control--number input').nth(2).fill('92')
  await page.locator('.cultivation-control--number input').nth(3).fill('88')
  await page.locator('.cultivation-control--number input').nth(4).fill('27.5')
  await page.locator('.cultivation-control--number input').nth(5).fill('24')
  await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
  await page.locator('.cultivation-preflight dl').waitFor({ state: 'visible' })
  await settle(page)
}

async function capture(browser, scenario) {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    deviceScaleFactor: 1,
    locale: 'zh-CN',
    colorScheme: 'light',
    reducedMotion: 'reduce',
  })
  const page = await context.newPage()
  const errors = { console: [], page: [] }
  page.on('console', message => { if (message.type() === 'error') errors.console.push(message.text()) })
  page.on('pageerror', error => errors.page.push(error.message))
  try {
    const query = new URLSearchParams({ route: '/expert/cultivation', fixtureState: scenario.fixtureState })
    await page.goto(`${origin}/?${query}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('.professional-workbench[data-visual-ready]').waitFor({ state: 'visible', timeout: 30000 })
    await page.waitForFunction(() => document.querySelector('.professional-application-header__status .app-status')?.textContent?.trim() !== '正在检查服务')
    await prepare(page, scenario)

    const beforeSubmit = await page.evaluate(() => {
      const preflight = [...document.querySelectorAll('.cultivation-preflight dl div')].map(element => element.textContent?.replace(/\s+/g, ' ').trim())
      const requests = window.__cultivationContractRequests || []
      const recommend = [...requests].reverse().find(item => item.url.includes('/recommend')) || null
      const rows = [...document.querySelectorAll('.cultivation-field-row')]
      const visibleButtons = [...document.querySelectorAll('.submit-area button')].filter(element => {
        const rect = element.getBoundingClientRect()
        return rect.width > 0 && rect.height > 0
      })
      return {
        preflight,
        recommend,
        requestCount: requests.length,
        selectedText: document.querySelector('.cultivation-readiness-summary')?.textContent?.replace(/\s+/g, ' ').trim() || '',
        rowCount: rows.length,
        rowText: rows.map(row => row.textContent?.replace(/\s+/g, ' ').trim()),
        primaryActionPresent: visibleButtons.some(button => button.textContent?.trim() === '生成栽培方案'),
        primaryActionDisabled: visibleButtons.find(button => button.textContent?.trim() === '生成栽培方案')?.disabled ?? null,
        stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
        globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
        secondSidebarCount: document.querySelectorAll('.professional-tool-workspace aside, .professional-tool-workspace [class*="local-rail"]').length,
        permanentRightRailCount: document.querySelectorAll('.app-shell__context').length,
        marketingHeroCount: document.querySelectorAll('.hero, [class*="marketing-hero"], .tool-header').length,
        engineeringTableCount: document.querySelectorAll('.cultivation-workspace table').length,
        horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
        bodyText: document.querySelector('.cultivation-workspace')?.textContent?.replace(/\s+/g, ' ').trim() || '',
      }
    })

    await page.evaluate(() => {
      window.scrollTo(0, 0)
      if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
    })
    await settle(page)
    const pixels = await page.screenshot({ path: path.join(visualRoot, scenario.file), fullPage: true, animations: 'disabled' })
    const screenshotDimensions = await page.evaluate(() => ({ width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight }))

    if (scenario.blocked === 0) {
      await page.getByRole('button', { name: '生成栽培方案', exact: true }).click()
      await page.locator('.cultivation-child-list').waitFor({ state: 'visible' })
    }
    const afterExecution = await page.evaluate(() => {
      const requests = window.__cultivationContractRequests || []
      const creates = requests.filter(item => item.url.includes('/create-task'))
      return {
        createCount: creates.length,
        create: creates.at(-1) || null,
        childCount: document.querySelectorAll('.cultivation-child-list > div').length,
        childText: [...document.querySelectorAll('.cultivation-child-list > div')].map(element => element.textContent?.replace(/\s+/g, ' ').trim()),
      }
    })

    let deselectRepreflight = null
    if (scenario.deselectBlocked) {
      const before = await page.evaluate(() => (window.__cultivationContractRequests || []).filter(item => item.url.includes('/recommend')).length)
      await page.getByRole('button', { name: /取消选择 北片试验田/ }).click()
      await page.waitForFunction(previous => (window.__cultivationContractRequests || []).filter(item => item.url.includes('/recommend')).length > previous, before)
      await page.getByRole('button', { name: '生成栽培方案', exact: true }).waitFor({ state: 'visible' })
      deselectRepreflight = await page.evaluate(() => {
        const requests = (window.__cultivationContractRequests || []).filter(item => item.url.includes('/recommend'))
        const last = requests.at(-1)
        return { recommendCount: requests.length, selectedFields: last?.body?.selected_fields || [] }
      })
    }

    return {
      id: scenario.id,
      file: scenario.file,
      expected: { mode: scenario.mode, selected: scenario.fields.length, ready: scenario.ready, blocked: scenario.blocked },
      screenshot: { ...screenshotDimensions, sha256: createHash('sha256').update(pixels).digest('hex') },
      beforeSubmit,
      afterExecution,
      deselectRepreflight,
      errors,
    }
  } finally {
    await context.close()
  }
}

const browser = await chromium.launch({ headless: true })
try {
  const evidence = []
  for (const scenario of scenarios) evidence.push(await capture(browser, scenario))

  for (const item of evidence) {
    assert.equal(item.screenshot.width, 1440, `${item.id}: screenshot width`)
    assert.equal(item.beforeSubmit.stageCount, 5, `${item.id}: stage count`)
    assert.equal(item.beforeSubmit.globalSidebarCount, 1, `${item.id}: global sidebar`)
    assert.equal(item.beforeSubmit.secondSidebarCount, 0, `${item.id}: second sidebar`)
    assert.equal(item.beforeSubmit.permanentRightRailCount, 0, `${item.id}: right rail`)
    assert.equal(item.beforeSubmit.marketingHeroCount, 0, `${item.id}: marketing hero`)
    assert.equal(item.beforeSubmit.engineeringTableCount, 0, `${item.id}: engineering table`)
    assert.equal(item.beforeSubmit.horizontalOverflow, false, `${item.id}: horizontal overflow`)
    assert.equal(item.beforeSubmit.rowCount, item.expected.selected, `${item.id}: field rows`)
    assert.match(item.beforeSubmit.selectedText, new RegExp(`Selected\\s*${item.expected.selected}`, 'i'), `${item.id}: selected summary`)
    assert.match(item.beforeSubmit.selectedText, new RegExp(`Ready\\s*${item.expected.ready}`, 'i'), `${item.id}: ready summary`)
    assert.match(item.beforeSubmit.selectedText, new RegExp(`Blocked\\s*${item.expected.blocked}`, 'i'), `${item.id}: blocked summary`)
    assert.equal(item.beforeSubmit.primaryActionPresent, item.expected.blocked === 0, `${item.id}: primary action visibility`)
    assert.equal(item.afterExecution.createCount, item.expected.blocked === 0 ? 1 : 0, `${item.id}: create count`)
    assert.equal(item.afterExecution.childCount, item.expected.blocked === 0 ? item.expected.selected : 0, `${item.id}: child count`)
    assert.deepEqual(item.beforeSubmit.recommend?.body?.selected_fields?.map(row => row.field_id), scenarios.find(scenario => scenario.id === item.id).fields, `${item.id}: exact field order`)
    assert.equal(item.beforeSubmit.recommend?.body?.selected_fields?.filter(row => row.effective_sampling_point_id).length, item.expected.ready, `${item.id}: exact sample readiness`)
    if (item.expected.blocked > 0) {
      assert.match(item.beforeSubmit.bodyText, /整批提交已阻断/)
      assert.match(item.beforeSubmit.bodyText, /任一田块未就绪时，不会创建任何子任务/)
    }
    if (item.expected.blocked === 0) {
      assert.deepEqual(item.afterExecution.create?.body?.selected_fields, item.beforeSubmit.recommend?.body?.selected_fields, `${item.id}: preflight/create identity`)
      assert.ok(item.afterExecution.create?.body?.idempotency_key, `${item.id}: idempotency key`)
    }
    assert.equal(item.errors.console.length, 0, `${item.id}: console errors`)
    assert.equal(item.errors.page.length, 0, `${item.id}: page errors`)
  }

  const multiReady = evidence.find(item => item.id === 'MULTI_READY')
  assert.notEqual(
    multiReady.afterExecution.create.body.selected_fields[0].effective_sampling_point_id,
    multiReady.afterExecution.create.body.selected_fields[1].effective_sampling_point_id,
    'multi ready fields must retain distinct samples',
  )
  assert.deepEqual(evidence.find(item => item.id === 'MULTI_BLOCKED').deselectRepreflight.selectedFields, [
    { field_id: 'field_visual_001', effective_sampling_point_id: 'sample_visual_001' },
  ], 'deselect blocked field must re-preflight the remaining field')

  await writeFile(
    path.join(runtimeRoot, 'CULTIVATION_REOPEN_1440_BROWSER_CONTRACT_EVIDENCE.json'),
    `${JSON.stringify({ gate: 'PASS', scenarios: evidence }, null, 2)}\n`,
    'utf8',
  )
  console.log(`V5_CULTIVATION_REOPEN_1440_CAPTURE=PASS scenarios=${evidence.length}`)
} finally {
  await browser.close()
}
