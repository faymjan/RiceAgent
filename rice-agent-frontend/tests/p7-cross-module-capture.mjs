/** TEST ONLY: deterministic P7 cross-module flow / history capture runtime. */
import { createHash } from 'node:crypto'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'P7_runtime', 'final_candidate')
const outputDir = resolve(root, 'screenshots')
const boardDir = resolve(root, 'flow_boards')
await mkdir(outputDir, { recursive: true })
await mkdir(boardDir, { recursive: true })
const base = 'http://127.0.0.1:58272/'
const field = 'field_visual_001'
const farm = 'farm_visual_001'
const season = 'season_visual_001'
const assetRgb = 'asset_visual_rgb001'
const assetM3m = 'asset_visual_m3m001'
const result = 'alg_result_rgb001'
const task = 'alg_task_rgb001'
const unreadableTask = 'alg_task_unreadable001'
const conversation = 'visual-conversation-001'
const withField = `farm=${farm}&field=${field}&season=${season}`
const fieldRoute = tab => `/fields/${field}?tab=${tab}&season=${season}`
const toolRoute = (tool, origin = 'field', extra = '') => `/expert/${tool}?origin=${origin}&returnField=${field}&returnTab=data&${withField}${extra}`
const resultRoute = (origin = 'field', extra = '') => `/results/${result}?origin=${origin}&returnField=${field}&returnTab=results&season=${season}${extra}`
const assistantRoute = (origin = 'field') => `/assistant/c/${conversation}?origin=${origin}&returnField=${field}&returnTab=overview&${withField}`
const knowledgeRoute = (origin, extra = '') => `/knowledge?origin=${origin}${extra ? `&${extra}` : ''}`
const taskRoute = id => `/tasks/${id}?origin=tool&returnTool=rgb&${withField}&asset=${assetRgb}&dose=AUTO`

const scenario = (id, title, viewport, states) => ({ id, title, viewport, states })
const state = (kind, route, expectedObject, selector, fixtureState = '') => ({ kind, route, expectedObject, selector, fixtureState })
const scenarios = [
  scenario('01', 'Field → Assistant → Field', 1440, [state('origin', fieldRoute('overview'), '东区一号田', '.field-page__workspace'), state('destination', assistantRoute(), '请结合东区一号田', '.assistant-page'), state('return', fieldRoute('overview'), '东区一号田', '.field-page__workspace')]),
  scenario('02', 'Field Result → Result Detail → Field Results', 1440, [state('origin', fieldRoute('results'), '当前田块成果', '.field-results'), state('destination', resultRoute(), '返回田块成果', '.result-detail-page__breadcrumb'), state('return', fieldRoute('results'), '当前田块成果', '.field-results')]),
  scenario('03', 'Field RGB Asset → RGB Tool → Field Data', 1440, [state('origin', fieldRoute('data'), '遥感影像', '.field-data'), state('destination', toolRoute('rgb', 'field', `&asset=${assetRgb}`), '返回田块数据', '.professional-tool > nav'), state('return', fieldRoute('data'), '田块数据', '.field-data')]),
  scenario('04', 'Field M3M Asset → Fail-closed Tool → Field Data', 390, [state('origin', fieldRoute('data'), '遥感影像', '.field-data'), state('destination', toolRoute('multispectral', 'field', `&asset=${assetM3m}`), '需要确认波段信息', '.tool-header__readiness'), state('return', fieldRoute('data'), '田块数据', '.field-data')]),
  scenario('05', 'Assistant Explicit Tool → RGB Tool → Assistant', 1440, [state('origin', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page'), state('destination', toolRoute('rgb', 'assistant', `&conversation=${conversation}&asset=${assetRgb}`), '返回智能助手', '.professional-tool > nav'), state('return', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page')]),
  scenario('06', 'Assistant Existing Result → Result → Assistant', 1440, [state('origin', `/assistant/c/${conversation}?${withField}`, '打开完整结果', '.assistant-page'), state('destination', `/results/${result}?origin=assistant&conversation=${conversation}`, '返回智能助手', '.result-detail-page__breadcrumb'), state('return', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page')]),
  scenario('07', 'Tool → Task Created → Tool', 1440, [state('origin', toolRoute('rgb', 'direct', `&asset=${assetRgb}`), '无人机 RGB 追肥处方', '.professional-tool'), state('destination', taskRoute(task), '返回专业工具', '.task-detail-page__breadcrumb'), state('return', `/expert/rgb?origin=tool-return&${withField}&asset=${assetRgb}&dose=AUTO`, '无人机 RGB 追肥处方', '.professional-tool')]),
  scenario('08', 'Task → Readable Result → Task', 1440, [state('origin', taskRoute(task), '成果可读取', '.task-detail-overview'), state('destination', `/results/${result}?origin=tool&returnTool=rgb&${withField}&asset=${assetRgb}&dose=AUTO`, '返回专业工具', '.result-detail-page__breadcrumb'), state('return', taskRoute(task), '任务详情', '.task-detail-page__breadcrumb')]),
  scenario('09', 'Task Succeeded → Result Unreadable', 1440, [state('origin', taskRoute(unreadableTask), '执行完成，但成果不可读取', '.task-detail-overview'), state('destination', taskRoute(unreadableTask), '成果尚不可读取', '.task-detail-overview'), state('return', `/expert/rgb?origin=tool-return&${withField}&asset=${assetRgb}&dose=AUTO`, '无人机 RGB 追肥处方', '.professional-tool')]),
  scenario('10', 'Result → Assistant Explain → Result', 1440, [state('origin', `/results/${result}`, '下一步', '.result-detail-page__panel'), state('destination', `/assistant/c/${conversation}?origin=result&returnResult=${result}&${withField}`, '请结合东区一号田', '.assistant-page'), state('return', `/results/${result}`, '下一步', '.result-detail-page__panel')]),
  scenario('11', 'Result → Knowledge → Return Result', 1440, [state('origin', `/results/${result}?tab=evidence`, '依据', '.result-detail-page__panel'), state('destination', knowledgeRoute('result', `returnResult=${result}&returnResultTab=evidence&q=追肥`), '返回成果', '.app-page-header__actions'), state('return', `/results/${result}?tab=evidence`, '依据', '.result-detail-page__panel')]),
  scenario('12', 'Assistant → Knowledge → Return Assistant', 1440, [state('origin', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page'), state('destination', knowledgeRoute('assistant', `conversation=${conversation}&${withField}`), '返回智能助手', '.app-page-header__actions'), state('return', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page')]),
  scenario('13', 'Evidence → Knowledge → Return', 1024, [state('origin', `/results/${result}?tab=evidence`, '依据', '.evidence-panel'), state('destination', knowledgeRoute('evidence', 'q=追肥'), '返回上一层', '.app-page-header__actions'), state('return', `/results/${result}?tab=evidence`, '依据', '.result-detail-page__panel')]),
  scenario('14', 'Knowledge Mobile List → Source → List', 390, [state('origin', '/knowledge', '知识资料', '.knowledge-page'), state('destination', '/knowledge?q=追肥&source=kb_doc_nitrogen001', '搜索结果', '.knowledge-page__collection'), state('return', '/knowledge?q=追肥', '搜索结果', '.knowledge-page__collection')]),
  scenario('15', 'Admin Authorized Deep Link', 1440, [state('origin', '/assistant', '今天想完成什么生产任务', '.assistant-page'), state('destination', '/admin', '知识与来源', '.admin-governance'), state('return', '/assistant', '今天想完成什么生产任务', '.assistant-page')]),
  scenario('16', 'Admin Unauthorized Deep Link', 390, [state('origin', '/assistant', '今天想完成什么生产任务', '.assistant-page'), state('destination', '/admin', '无权访问此页面', '.app-empty-state', 'admin-unauthorized'), state('return', '/assistant', '今天想完成什么生产任务', '.assistant-page')]),
  scenario('17', 'Browser Back/Forward Field → Tool', 1024, [state('origin', fieldRoute('data'), '田块数据', '.field-data'), state('destination', toolRoute('rgb', 'field', `&asset=${assetRgb}`), '返回田块数据', '.professional-tool > nav'), state('return', fieldRoute('data'), '田块数据', '.field-data')]),
  scenario('18', 'Refresh Result Detail Direct Route', 1440, [state('origin', `/results/${result}`, '下一步', '.result-detail-page__panel'), state('destination', `/results/${result}`, '下一步', '.result-detail-page__panel'), state('return', `/results/${result}`, '下一步', '.result-detail-page__panel')]),
  scenario('19', 'Refresh Conversation Deep Link', 390, [state('origin', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page'), state('destination', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page'), state('return', `/assistant/c/${conversation}?${withField}`, '请结合东区一号田', '.assistant-page')]),
  scenario('20', 'Invalid Stale Context Fails Safe', 390, [state('origin', `/expert/rgb?origin=field&returnField=${field}&returnTab=data&farm=bad_scope&field=bad_scope&season=bad_scope&asset=bad_scope`, '无人机 RGB 追肥处方', '.professional-tool'), state('destination', `/expert/rgb?origin=field&returnField=${field}&returnTab=data&farm=bad_scope&field=bad_scope&season=bad_scope&asset=bad_scope`, '还需要选择田块', '.professional-tool'), state('return', '/expert', '专业工具', '#primary-workspace')]),
]

let staleFrameScreenshotCount = 0
let expectedObjectVisualMismatchCount = 0
const manifest = []
const history = []

async function stable(page, selector) {
  await page.waitForFunction(target => {
    const element = document.querySelector(target)
    if (!element) return false
    const first = element.getBoundingClientRect()
    return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => {
      const second = element.getBoundingClientRect()
      resolve(Math.abs(first.x - second.x) < .5 && Math.abs(first.y - second.y) < .5 && Math.abs(first.width - second.width) < .5 && Math.abs(first.height - second.height) < .5)
    })))
  }, selector)
}

async function capture(item) {
  const context = await browser.newContext({ viewport: { width: item.viewport, height: item.viewport <= 390 ? 844 : 900 }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  const consoleErrors = []; const pageErrors = []
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
  page.on('pageerror', error => pageErrors.push(String(error)))
  try {
    const url = `${base}?route=${encodeURIComponent(item.route)}${item.fixtureState ? `&fixtureState=${encodeURIComponent(item.fixtureState)}` : ''}`
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 })
    await page.locator(item.selector).first().waitFor({ state: 'visible', timeout: 20000 })
    await page.waitForFunction(() => document.fonts.status === 'loaded')
    await page.evaluate(() => document.fonts.ready)
    if (await page.locator('.app-skeleton:visible').count()) throw new Error('Loading skeleton remained visible at capture boundary')
    const expected = page.locator(item.selector).filter({ hasText: item.expectedObject }).first()
    await expected.waitFor({ state: 'visible', timeout: 15000 })
    await stable(page, item.selector)
    const before = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '', overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth, text: document.body.innerText }))
    if (before.state !== 'ready') throw new Error(`Capture precondition failed: ${JSON.stringify(before)}`)
    if (/origin=|returnTo|context payload|router state/i.test(before.text)) throw new Error('Raw route-state copy leaked into product UI')
    const box = await expected.boundingBox()
    const inViewport = Boolean(box && box.width > 2 && box.height > 2 && box.x + box.width > 0 && box.x < item.viewport && box.y + box.height > 0 && box.y < (item.viewport <= 390 ? 844 : 900))
    if (!inViewport) { expectedObjectVisualMismatchCount += 1; throw new Error(`Expected object outside viewport: ${item.expectedObject}`) }
    const file = `${item.scenario}-${item.kind}-${item.viewport}.png`
    const pixels = await page.screenshot({ path: resolve(outputDir, file), animations: 'disabled' })
    const pixelProof = await expected.screenshot()
    const after = await page.evaluate(() => ({ routeName: document.body.dataset.visualRoute || '', state: document.body.dataset.visualState || '' }))
    if (after.routeName !== before.routeName || after.state !== 'ready' || !(await expected.isVisible())) { staleFrameScreenshotCount += 1; throw new Error('DOM/pixel parity sanity check failed') }
    manifest.push({ scenario: item.scenario, scenarioTitle: item.scenarioTitle, stage: item.kind, file, viewport: { width: item.viewport, height: item.viewport <= 390 ? 844 : 900 }, route: item.route, state: item.kind, fixtureSource: 'tests/fixtures/final-ui-visual-fixture-harness.ts + final-ui-visual-fixture-backend.mjs (TEST ONLY)', expectedVisibleObject: item.expectedObject, expectedSelector: item.selector, scrollState: 'top/default', consoleErrors, pageErrors, horizontalOverflow: before.overflow, expectedVisibleInViewport: inViewport, screenshotSha256: createHash('sha256').update(pixels).digest('hex'), pixelProofSha256: createHash('sha256').update(pixelProof).digest('hex') })
  } finally { await context.close() }
}

async function historyCheck(name, from, click, expectedPath, backPath) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  try {
    await page.goto(`${base}?route=${encodeURIComponent(from)}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 })
    await click(page)
    await page.waitForURL(url => new URL(url).pathname === expectedPath, { timeout: 15000 })
    await page.goBack({ waitUntil: 'domcontentloaded' })
    await page.waitForURL(url => new URL(url).pathname === backPath, { timeout: 15000 })
    await page.goForward({ waitUntil: 'domcontentloaded' })
    await page.waitForURL(url => new URL(url).pathname === expectedPath, { timeout: 15000 })
    history.push({ name, pass: true, expectedPath, backPath })
  } catch (error) { history.push({ name, pass: false, error: String(error) }) } finally { await context.close() }
}

async function mobileKnowledgeSourceCheck() {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
  const page = await context.newPage()
  try {
    await page.goto(`${base}?route=${encodeURIComponent('/knowledge?q=追肥')}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('[data-visual-ready]').first().waitFor({ state: 'visible', timeout: 30000 })
    await page.locator('.knowledge-page__list button').first().click()
    await page.locator('.knowledge-page__reading').waitFor({ state: 'visible', timeout: 15000 })
    await page.getByRole('button', { name: '返回资料列表' }).click()
    await page.locator('.knowledge-page__collection').waitFor({ state: 'visible', timeout: 15000 })
    history.push({ name: 'Knowledge Mobile List → Source → List', pass: true, contract: 'local-state-return', expectedPath: '/knowledge' })
  } catch (error) { history.push({ name: 'Knowledge Mobile List → Source → List', pass: false, error: String(error) }) } finally { await context.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  for (const flow of scenarios) for (const item of flow.states) await capture({ ...item, scenario: flow.id, scenarioTitle: flow.title, viewport: flow.viewport })
  await historyCheck('Field Result → Result → Back → Forward', fieldRoute('results'), page => page.locator('.field-results .result-card').first().click(), `/results/${result}`, `/fields/${field}`)
  await historyCheck('Result Evidence → Knowledge → Back → Forward', `/results/${result}?tab=evidence`, page => page.getByRole('button', { name: '查找相关资料' }).click(), '/knowledge', `/results/${result}`)
  await historyCheck('Field RGB Asset → Tool → Back → Forward', fieldRoute('data'), async page => { await page.locator('.asset-row').first().getByRole('button', { name: /查看 .*详情/ }).click(); await page.getByRole('button', { name: '使用 RGB 追肥工具' }).click() }, '/expert/rgb', `/fields/${field}`)
  await historyCheck('Task → Readable Result → Back → Forward', taskRoute(task), page => page.getByRole('button', { name: '查看成果' }).click(), `/results/${result}`, `/tasks/${task}`)
  await historyCheck('Result → Assistant Explain → Back → Forward', `/results/${result}`, page => page.getByRole('button', { name: '解释这份处方' }).click(), '/assistant', `/results/${result}`)
  await mobileKnowledgeSourceCheck()
} finally { await browser.close() }

const boards = []
for (const flow of scenarios.slice(0, 12)) {
  const files = manifest.filter(item => item.scenario === flow.id).map(item => item.file)
  const images = await Promise.all(files.map(async file => `data:image/png;base64,${(await readFile(resolve(outputDir, file))).toString('base64')}`))
  const boardHtml = `<!doctype html><meta charset="utf-8"><style>body{background:#f4f7f6;color:#17211f;font:16px system-ui;margin:0;padding:28px}h1{font-size:22px;margin:0 0 18px}.flow{display:grid;gap:14px;grid-template-columns:repeat(3,1fr)}figure{background:#fff;border:1px solid #dce5e2;margin:0;padding:10px}figcaption{font-weight:700;margin-bottom:8px}img{display:block;width:100%;height:auto}</style><h1>P7 Flow ${flow.id} · ${flow.title}</h1><main class="flow">${images.map((image, index) => `<figure><figcaption>${['起点', '到达', '返回'][index]}</figcaption><img src="${image}"></figure>`).join('')}</main>`
  const boardPath = resolve(boardDir, `P7-FLOW-${flow.id}.html`)
  await writeFile(boardPath, boardHtml)
  const boardBrowser = await chromium.launch({ headless: true })
  const page = await boardBrowser.newPage({ viewport: { width: 1800, height: 1050 }, deviceScaleFactor: 1 })
  await page.goto(pathToFileURL(boardPath).href, { waitUntil: 'load' })
  const pixels = await page.screenshot({ path: resolve(boardDir, `P7-FLOW-${flow.id}.png`), fullPage: true })
  boards.push({ scenario: flow.id, title: flow.title, file: `P7-FLOW-${flow.id}.png`, sha256: createHash('sha256').update(pixels).digest('hex') })
  await boardBrowser.close()
}

const passedHistory = history.filter(item => item.pass).length
const domPixelParity = manifest.length === 60 && staleFrameScreenshotCount === 0 && expectedObjectVisualMismatchCount === 0 ? 'PASS' : 'FAIL'
await writeFile(resolve(root, 'SCREENSHOT_FLOW_MANIFEST.json'), JSON.stringify({ generatedAt: new Date().toISOString(), scenarioCount: scenarios.length, screenshotCount: manifest.length, flowBoardCount: boards.length, staleFrameScreenshotCount, expectedObjectVisualMismatchCount, domPixelParity, browserBackStateContinuity: passedHistory === history.length ? 'PASS' : 'FAIL', browserForwardStateContinuity: passedHistory === history.length ? 'PASS' : 'FAIL', history, screenshots: manifest, boards }, null, 2))
console.log(`P7_E2E_SCENARIO_COUNT=${scenarios.length}`)
console.log(`P7_FLOW_BOARD_COUNT=${boards.length}`)
console.log(`VISUAL_CAPTURE_DOM_PIXEL_PARITY=${domPixelParity}`)
console.log(`STALE_FRAME_SCREENSHOT_COUNT=${staleFrameScreenshotCount}`)
console.log(`SCREENSHOT_EXPECTED_OBJECT_VISUAL_MISMATCH_COUNT=${expectedObjectVisualMismatchCount}`)
console.log(`BROWSER_HISTORY_PASS_COUNT=${passedHistory}/${history.length}`)
