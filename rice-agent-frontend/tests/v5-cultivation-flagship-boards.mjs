/** TEST ONLY: concise review matrices for Cultivation responsive/state finalization. */
import { readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = process.env.V5_CULTIVATION_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_CULTIVATION_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_CULTIVATION_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const visualRoot = path.join(artifactRoot, 'visual')
const screenshotRoot = path.join(visualRoot, 'screenshots')
const runtimeRoot = path.join(artifactRoot, 'runtime')
const regressionRoot = path.join(artifactRoot, 'regression', 'visual', 'screenshots')
const accepted1440 = path.resolve('..', 'V5_CULTIVATION_FLAGSHIP_runtime', 'FINAL', 'visual', 'V5_CULTIVATION_FLAGSHIP_1440_FINAL.png')

const responsive = [
  { label: '1920 × 1080 · Ready', file: 'V5_CULTIVATION_FINAL_READY_1920.png', width: 1920, height: 1080 },
  { label: '1440 × 900 · Ready', file: 'V5_CULTIVATION_FINAL_READY_1440.png', width: 1440, height: 900 },
  { label: '1024 × 768 · Ready', file: 'V5_CULTIVATION_FINAL_READY_1024.png', width: 1024, height: 768 },
  { label: '768 × 1024 · Ready', file: 'V5_CULTIVATION_FINAL_READY_768.png', width: 768, height: 1024 },
  { label: '390 × 844 · Ready', file: 'V5_CULTIVATION_FINAL_READY_390.png', width: 390, height: 844 },
]
const states = [
  { label: '1440 · Ready', file: 'V5_CULTIVATION_FINAL_READY_1440.png' },
  { label: '390 · Ready', file: 'V5_CULTIVATION_FINAL_READY_390.png' },
  { label: '1440 · Service blocked', file: 'V5_CULTIVATION_FINAL_BLOCKED_SERVICE_1440.png' },
  { label: '390 · Service blocked', file: 'V5_CULTIVATION_FINAL_BLOCKED_SERVICE_390.png' },
  { label: '1440 · Running handoff', file: 'V5_CULTIVATION_FINAL_RUNNING_1440.png' },
  { label: '390 · Running handoff', file: 'V5_CULTIVATION_FINAL_RUNNING_390.png' },
  { label: '1440 · Result handoff', file: 'V5_CULTIVATION_FINAL_RESULT_1440.png' },
  { label: '390 · Result handoff', file: 'V5_CULTIVATION_FINAL_RESULT_390.png' },
  { label: '390 · Missing scope', file: 'V5_CULTIVATION_FINAL_MISSING_SCOPE_390.png' },
]
const regression = [
  { label: 'RGB 1920 · Ready', file: 'V5_M3M_FINAL_RGB_READY_AUTO_1920.png', root: regressionRoot },
  { label: 'RGB 1440 · USER_RANGE', file: 'V5_M3M_FINAL_RGB_USER_RANGE_1440.png', root: regressionRoot },
  { label: 'RGB 390 · Invalid', file: 'V5_M3M_FINAL_RGB_INVALID_390.png', root: regressionRoot },
  { label: 'M3M 1920 · Fail closed', file: 'V5_M3M_FINAL_AUTO_1920.png', root: regressionRoot },
  { label: 'M3M 1440 · USER_RANGE', file: 'V5_M3M_FINAL_USER_RANGE_1440.png', root: regressionRoot },
  { label: 'M3M 390 · Invalid + band block', file: 'V5_M3M_FINAL_USER_RANGE_INVALID_390.png', root: regressionRoot },
]

async function asDataUrl(item) {
  const source = item.absolutePath || path.join(item.root || screenshotRoot, item.file)
  return `data:image/png;base64,${(await readFile(source)).toString('base64')}`
}

async function render(browser, { output, title, subtitle, items, columns, width, frameHeight, blur = false }) {
  const hydrated = await Promise.all(items.map(async item => ({ ...item, src: await asDataUrl(item) })))
  const rows = Math.ceil(items.length / columns)
  const height = 82 + rows * (frameHeight + 38) + Math.max(0, rows - 1) * 12 + 22
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:18px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:13px}h1{font-size:20px;margin:0}header span{color:#647a7f;font-size:11px}
      main{display:grid;gap:12px;grid-template-columns:repeat(${columns},minmax(0,1fr))}article{background:#fff;border:1px solid #ccdadd;border-radius:9px;overflow:hidden}
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;font-size:11px;font-weight:700;height:34px;padding:0 10px}.frame{align-items:center;background:#f6f9f9;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:100%;max-width:100%;object-fit:contain;transform:${blur ? 'scale(1.025)' : 'none'};width:100%}
    </style></head><body><header><h1>${title}</h1><span>${subtitle}</span></header><main>${hydrated.map(item => `<article><div class="label">${item.label}</div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, output), animations: 'disabled' })
  } finally { await page.close() }
}

async function renderTightThirtyPercent(browser) {
  const hydrated = await Promise.all(responsive.map(async item => ({ ...item, src: await asDataUrl(item), displayWidth: Math.round(item.width * .3), displayHeight: Math.round(item.height * .3) })))
  const gap = 10
  const bodyPadding = 18
  const width = hydrated.reduce((sum, item) => sum + item.displayWidth + 2, 0) + gap * (hydrated.length - 1) + bodyPadding * 2
  const height = Math.max(...hydrated.map(item => item.displayHeight)) + 112
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:${bodyPadding}px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:12px}h1{font-size:20px;margin:0}header span{color:#647a7f;font-size:11px}
      main{align-items:flex-start;display:flex;gap:${gap}px}article{background:#fff;border:1px solid #ccdadd;border-radius:8px;overflow:hidden}.label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;font-size:10px;font-weight:700;height:32px;padding:0 8px}.frame{background:#f6f9f9;line-height:0}.frame img{display:block}
    </style></head><body><header><h1>Cultivation · Tight 30% Matrix</h1><span>exact 30% page scale · no oversized empty canvas</span></header><main>${hydrated.map(item => `<article style="width:${item.displayWidth + 2}px"><div class="label">${item.label}</div><div class="frame"><img src="${item.src}" width="${item.displayWidth}" height="${item.displayHeight}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, 'V5_CULTIVATION_FINAL_30_PERCENT_MATRIX.png'), animations: 'disabled' })
  } finally { await page.close() }
}

async function compare1440(browser) {
  const [before, after] = await Promise.all([asDataUrl({ absolutePath: accepted1440 }), asDataUrl({ file: 'V5_CULTIVATION_FINAL_READY_1440.png' })])
  const page = await browser.newPage({ viewport: { width: 10, height: 10 } })
  try {
    return await page.evaluate(async ([beforeUrl, afterUrl]) => {
      const load = src => new Promise((resolve, reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = src })
      const [a, b] = await Promise.all([load(beforeUrl), load(afterUrl)])
      if (a.width !== b.width || a.height !== b.height) return { sameDimensions: false, before: [a.width, a.height], after: [b.width, b.height] }
      const canvas = document.createElement('canvas')
      canvas.width = a.width
      canvas.height = a.height
      const context = canvas.getContext('2d', { willReadFrequently: true })
      context.drawImage(a, 0, 0)
      const first = context.getImageData(0, 0, canvas.width, canvas.height).data
      context.clearRect(0, 0, canvas.width, canvas.height)
      context.drawImage(b, 0, 0)
      const second = context.getImageData(0, 0, canvas.width, canvas.height).data
      let changed = 0
      let significant = 0
      for (let index = 0; index < first.length; index += 4) {
        const delta = Math.max(Math.abs(first[index] - second[index]), Math.abs(first[index + 1] - second[index + 1]), Math.abs(first[index + 2] - second[index + 2]))
        if (delta > 0) changed += 1
        if (delta > 16) significant += 1
      }
      const pixels = canvas.width * canvas.height
      return { sameDimensions: true, changedPercent: Number((changed / pixels * 100).toFixed(4)), significantPercent: Number((significant / pixels * 100).toFixed(4)) }
    }, [before, after])
  } finally { await page.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  const subtitle = 'real production component · registered states · reduced motion'
  await render(browser, { output: 'V5_CULTIVATION_FINAL_RESPONSIVE_MATRIX.png', title: 'Cultivation · Responsive Matrix', subtitle, items: responsive, columns: 3, width: 1800, frameHeight: 350 })
  await render(browser, { output: 'V5_CULTIVATION_FINAL_STATE_MATRIX.png', title: 'Cultivation · Real State Matrix', subtitle, items: states, columns: 3, width: 1800, frameHeight: 340 })
  await renderTightThirtyPercent(browser)
  await render(browser, { output: 'V5_CULTIVATION_FINAL_BLUR_MATRIX.png', title: 'Cultivation · Blur Structure Matrix', subtitle: 'ready, blocked, running, and result hierarchy', items: [states[0], states[1], states[3], states[5], states[7]], columns: 3, width: 1800, frameHeight: 350, blur: true })
  await render(browser, { output: 'V5_CULTIVATION_FINAL_1440_BEFORE_AFTER.png', title: 'Cultivation 1440 · Accepted Direction vs Finalization', subtitle: 'architecture frozen · responsive/copy-only finalization', items: [{ label: 'Before · Human-accepted 1440', file: 'accepted-1440.png', absolutePath: accepted1440 }, { label: 'After · finalization candidate', file: 'V5_CULTIVATION_FINAL_READY_1440.png' }], columns: 2, width: 1800, frameHeight: 520 })
  await render(browser, { output: 'V5_CULTIVATION_FINAL_RGB_M3M_REGRESSION_MATRIX.png', title: 'Accepted RGB / M3M · Shared Regression', subtitle: 'ready, configurable, invalid, and fail-closed states', items: regression, columns: 3, width: 1800, frameHeight: 350 })
  const comparison = await compare1440(browser)
  if (!comparison.sameDimensions || comparison.significantPercent > 2) throw new Error(`Cultivation 1440 material drift: ${JSON.stringify(comparison)}`)
  await writeFile(path.join(runtimeRoot, 'CULTIVATION_1440_BEFORE_AFTER.json'), `${JSON.stringify(comparison, null, 2)}\n`, 'utf8')
  console.log('V5_CULTIVATION_FINALIZATION_BOARDS=PASS')
} finally { await browser.close() }
