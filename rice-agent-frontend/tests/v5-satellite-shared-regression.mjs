/** TEST ONLY: 1440 shared-family visual regression after Satellite composition. */
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_SATELLITE_ORIGIN || 'http://127.0.0.1:58272'
const artifactRoot = process.env.V5_SATELLITE_ARTIFACT_ROOT ? path.resolve(process.env.V5_SATELLITE_ARTIFACT_ROOT) : path.resolve('..', 'V5_SATELLITE_FLAGSHIP_runtime', 'ITERATION_1')
const candidateRoot = path.join(artifactRoot, 'regression', 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
await Promise.all([mkdir(candidateRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const scenarios = [
  { family: 'RGB', route: '/expert/rgb', file: 'V5_M3M_FINAL_RGB_READY_AUTO_1440.png', accepted: path.resolve('..', 'V5_M3M_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1', 'visual', 'screenshots', 'V5_M3M_FINAL_RGB_READY_AUTO_1440.png'), asset: 'asset_visual_rgb001', check: true, action: '生成追肥处方' },
  { family: 'M3M', route: '/expert/multispectral', file: 'V5_M3M_FINAL_AUTO_1440.png', accepted: path.resolve('..', 'V5_M3M_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1', 'visual', 'screenshots', 'V5_M3M_FINAL_AUTO_1440.png'), asset: 'asset_visual_m3m001', blocked: '波段信息未确认，当前不能执行' },
  { family: 'CULTIVATION', route: '/expert/cultivation', file: 'V5_CULTIVATION_FINAL_READY_1440.png', accepted: path.resolve('..', 'V5_CULTIVATION_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1', 'visual', 'screenshots', 'V5_CULTIVATION_FINAL_READY_1440.png'), check: true, action: '生成栽培方案' },
  { family: 'PHENOLOGY', route: '/expert/phenology', file: 'V5_PHENOLOGY_FINAL_READY_1440.png', accepted: path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1', 'visual', 'screenshots', 'V5_PHENOLOGY_FINAL_READY_1440.png'), check: true, action: '预测生育期' },
]

async function settle(page) {
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
}

async function prepare(page, scenario) {
  const selects = page.locator('.context-selector select')
  await selects.nth(0).selectOption('farm_visual_001')
  await selects.nth(1).selectOption('field_visual_001')
  await selects.nth(2).selectOption('season_visual_001')
  if (scenario.asset) await page.locator('.asset-selector select').selectOption(scenario.asset)
  if (scenario.check) await page.getByRole('button', { name: '检查分析条件', exact: true }).click()
  if (scenario.action) await page.getByRole('button', { name: scenario.action, exact: true }).waitFor({ state: 'visible', timeout: 15000 })
  if (scenario.blocked) await page.getByText(scenario.blocked, { exact: true }).waitFor({ state: 'visible', timeout: 15000 })
  await page.evaluate(() => { window.scrollTo(0, 0); if (document.activeElement instanceof HTMLElement) document.activeElement.blur() })
  await settle(page)
}

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
const comparisons = []
try {
  for (const scenario of scenarios) {
    await page.goto(`${origin}/?${new URLSearchParams({ route: scenario.route })}`, { waitUntil: 'domcontentloaded', timeout: 30000 })
    await page.locator('.professional-workbench[data-visual-ready]').waitFor({ state: 'visible', timeout: 30000 })
    await prepare(page, scenario)
    const candidatePath = path.join(candidateRoot, scenario.file)
    await page.screenshot({ path: candidatePath, animations: 'disabled' })
    const [accepted, candidate] = await Promise.all([readFile(scenario.accepted), readFile(candidatePath)])
    const metrics = await page.evaluate(async ([acceptedUrl, candidateUrl]) => {
      const load = source => new Promise((resolve, reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = source })
      const [a, b] = await Promise.all([load(acceptedUrl), load(candidateUrl)])
      if (a.width !== b.width || a.height !== b.height) return { sizeMismatch: true }
      const canvas = document.createElement('canvas'); canvas.width = a.width; canvas.height = a.height
      const context = canvas.getContext('2d', { willReadFrequently: true }); context.drawImage(a, 0, 0)
      const first = context.getImageData(0, 0, canvas.width, canvas.height).data; context.clearRect(0, 0, canvas.width, canvas.height); context.drawImage(b, 0, 0)
      const second = context.getImageData(0, 0, canvas.width, canvas.height).data; let changed = 0; let significant = 0
      for (let index = 0; index < first.length; index += 4) { const delta = Math.max(Math.abs(first[index] - second[index]), Math.abs(first[index + 1] - second[index + 1]), Math.abs(first[index + 2] - second[index + 2])); if (delta > 0) changed += 1; if (delta > 16) significant += 1 }
      const pixels = canvas.width * canvas.height
      return { sizeMismatch: false, changedPercent: Number((changed / pixels * 100).toFixed(4)), significantPercent: Number((significant / pixels * 100).toFixed(4)) }
    }, [`data:image/png;base64,${accepted.toString('base64')}`, `data:image/png;base64,${candidate.toString('base64')}`])
    comparisons.push({ family: scenario.family, file: scenario.file, ...metrics })
  }
} finally { await page.close(); await browser.close() }

const result = Object.fromEntries(comparisons.map(item => [item.family, item.sizeMismatch || item.significantPercent > 2 ? 'MATERIAL' : item.changedPercent > 0 ? 'NON_MATERIAL' : 'NONE']))
await writeFile(path.join(runtimeRoot, 'SATELLITE_SHARED_VISUAL_REGRESSION.json'), `${JSON.stringify({ threshold: 'size mismatch or >2% significant pixels', result, comparisons }, null, 2)}\n`, 'utf8')
for (const family of ['RGB', 'M3M', 'CULTIVATION', 'PHENOLOGY']) console.log(`${family}_VISUAL_REGRESSION=${result[family]}`)
if (Object.values(result).includes('MATERIAL')) process.exitCode = 1
