/** TEST ONLY: keyboard/ARIA smoke for the five accepted V5 professional tools. */
import assert from 'node:assert/strict'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_FINAL_ACCESSIBILITY_ORIGIN || 'http://127.0.0.1:58272'
const runtimeRoot = process.env.V5_FINAL_REVALIDATION_ROOT
  ? path.resolve(process.env.V5_FINAL_REVALIDATION_ROOT, 'runtime')
  : path.resolve('..', 'V5_FINAL_PRODUCT_REVALIDATION_runtime', 'runtime')
await mkdir(runtimeRoot, { recursive: true })

const errors = { console: [], page: [] }
const evidence = { tools: [], cultivation: {}, satellite: {}, errors }

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function open(page, route, fixtureState = '') {
  const query = new URLSearchParams({ route })
  if (fixtureState) query.set('fixtureState', fixtureState)
  await page.goto(`${origin}/?${query}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
  await page.locator('.professional-workbench[data-visual-ready]').waitFor({ state: 'visible', timeout: 30000 })
  await page.waitForFunction(() => document.querySelector('.professional-application-header__status .app-status')?.textContent?.trim() !== '正在检查服务')
  await settle(page)
}

function watch(page) {
  page.on('console', message => { if (message.type() === 'error') errors.console.push(message.text()) })
  page.on('pageerror', error => errors.page.push(error.message))
}

async function focusVisible(locator) {
  return locator.evaluate(element => {
    const style = getComputedStyle(element)
    return parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none'
  })
}

const browser = await chromium.launch({ headless: true })
try {
  const toolRoutes = [
    ['RGB', '/expert/rgb', 3],
    ['M3M', '/expert/multispectral', 3],
    ['CULTIVATION', '/expert/cultivation', 5],
    ['PHENOLOGY', '/expert/phenology', 3],
    ['SATELLITE', '/expert/satellite', 3],
  ]
  for (const [tool, route, expectedStages] of toolRoutes) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', reducedMotion: 'reduce' })
    const page = await context.newPage()
    watch(page)
    await open(page, route)
    const stages = page.locator('.professional-stage-awareness button')
    assert.equal(await stages.count(), expectedStages)
    const first = stages.first()
    await first.focus()
    const visible = await focusVisible(first)
    await first.press('Enter')
    assert.equal(await first.evaluate(element => document.activeElement === element), true)
    assert.equal(await page.locator('.professional-stage-awareness [aria-current="step"]').count(), 1)
    evidence.tools.push({ tool, route, stageCount: expectedStages, stageKeyboard: 'PASS', focusVisible: visible, ariaCurrentCount: 1 })
    assert.equal(visible, true)
    await context.close()
  }

  const cultivationContext = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', reducedMotion: 'reduce' })
  const cultivation = await cultivationContext.newPage()
  watch(cultivation)
  await open(cultivation, '/expert/cultivation', 'cultivation-scale-ready')
  const controls = cultivation.locator('.cultivation-control select')
  await controls.nth(0).selectOption('farm_visual_001')
  await cultivation.getByRole('radio', { name: '多田块', exact: true }).click()
  for (let index = 0; index < 12; index += 1) await cultivation.locator('.cultivation-field-options button').nth(index).click()
  await controls.nth(1).selectOption('season_visual_001')
  await cultivation.waitForFunction(() => document.querySelectorAll('.cultivation-field-row').length === 12)
  const detail = cultivation.getByRole('button', { name: '查看详情', exact: true }).first()
  assert.equal(await detail.getAttribute('aria-expanded'), 'false')
  await detail.focus()
  const detailFocusVisible = await focusVisible(detail)
  await detail.press('Enter')
  await cultivation.waitForFunction(() => document.querySelectorAll('.cultivation-sample-facts').length === 1)
  const expandedDetail = cultivation.getByRole('button', { name: '收起详情', exact: true }).first()
  assert.equal(await expandedDetail.getAttribute('aria-expanded'), 'true')
  await expandedDetail.press('Enter')
  await cultivation.waitForFunction(() => document.querySelectorAll('.cultivation-sample-facts').length === 0)
  assert.equal(await detail.getAttribute('aria-expanded'), 'false')
  evidence.cultivation.progressiveDetail = { keyboard: 'PASS', focusVisible: detailFocusVisible, expandedFactGroups: 1, collapsedFactGroups: 0 }
  assert.equal(detailFocusVisible, true)
  await cultivationContext.close()

  const scaleContext = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', reducedMotion: 'reduce' })
  const scale = await scaleContext.newPage()
  watch(scale)
  await open(scale, '/expert/cultivation', 'cultivation-scale-100')
  await scale.locator('.cultivation-control select').nth(0).selectOption('farm_visual_001')
  await scale.getByRole('radio', { name: '多田块', exact: true }).click()
  const disclosure = scale.getByRole('button', { name: '查看或管理田块', exact: true })
  await disclosure.focus()
  const disclosureFocusVisible = await focusVisible(disclosure)
  await disclosure.press('Enter')
  await scale.waitForFunction(() => document.querySelectorAll('.cultivation-field-options button').length === 100)
  const options = scale.locator('.cultivation-field-options button')
  await options.first().focus()
  await options.first().press('Space')
  await options.last().focus()
  await options.last().press('Space')
  const selectedCount = await scale.locator('.cultivation-field-options button[aria-checked="true"]').count()
  assert.equal(selectedCount, 2)
  const done = scale.getByRole('button', { name: '完成选择', exact: true })
  await done.focus()
  await scale.keyboard.press('Enter')
  await scale.waitForTimeout(100)
  const collapsedCount = await scale.locator('.cultivation-field-options button').count()
  const collapsedDisclosureCount = await scale.getByRole('button', { name: '查看或管理田块', exact: true }).count()
  assert.equal(collapsedCount, 2)
  assert.equal(collapsedDisclosureCount, 1)
  assert.equal(await scale.getByRole('button', { name: '查看或管理田块', exact: true }).getAttribute('aria-expanded'), 'false')
  evidence.cultivation.hundredFieldSelector = { keyboard: 'PASS', focusVisible: disclosureFocusVisible, expandedOptionCount: 100, selectedBySpace: selectedCount, collapsedSelectedOptionCount: collapsedCount }
  assert.equal(disclosureFocusVisible, true)
  await scaleContext.close()

  const satelliteContext = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', reducedMotion: 'reduce' })
  const satellite = await satelliteContext.newPage()
  watch(satellite)
  await open(satellite, '/expert/satellite')
  const checkbox = satellite.getByRole('checkbox', { name: /已确认真实 AOI \/ 卫星覆盖条件/ })
  assert.equal(await checkbox.isChecked(), false)
  await checkbox.focus()
  const checkboxFocusVisible = await focusVisible(checkbox)
  await checkbox.press('Space')
  assert.equal(await checkbox.isChecked(), true)
  evidence.satellite = { associatedLabel: 'PASS', keyboardToggle: 'PASS', focusVisible: checkboxFocusVisible }
  assert.equal(checkboxFocusVisible, true)
  await satelliteContext.close()
} finally {
  await browser.close()
}

assert.deepEqual(errors, { console: [], page: [] })
await writeFile(path.join(runtimeRoot, 'V5_FINAL_ACCESSIBILITY_KEYBOARD_EVIDENCE.json'), `${JSON.stringify({ status: 'PASS', ...evidence }, null, 2)}\n`, 'utf8')
console.log('V5_FINAL_ACCESSIBILITY_KEYBOARD=PASS tools=5 cultivation=2 satellite=1')
