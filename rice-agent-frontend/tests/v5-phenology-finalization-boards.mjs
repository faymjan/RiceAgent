/** TEST ONLY: concise Phenology responsive/state/family review boards. */
import { readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = process.env.V5_PHENOLOGY_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_PHENOLOGY_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const visualRoot = path.join(artifactRoot, 'visual')
const screenshotRoot = path.join(visualRoot, 'screenshots')
const accepted1440 = path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_runtime', 'ITERATION_1', 'visual', 'screenshots', 'V5_PHENOLOGY_FLAGSHIP_1440_FINAL.png')
const regressionRoot = path.join(artifactRoot, 'regression', 'visual', 'screenshots')
const cultivationRoot = path.join(artifactRoot, 'regression', 'cultivation', 'visual', 'screenshots')

const responsive = [[1920, 1080], [1440, 900], [1024, 768], [768, 1024], [390, 844]].map(([width, height]) => ({ label: `${width}px · READY`, file: `V5_PHENOLOGY_FINAL_READY_${width}.png`, sourceWidth: width, sourceHeight: height }))
const states = [
  { label: '1440 · READY', file: 'V5_PHENOLOGY_FINAL_READY_1440.png' },
  { label: '390 · READY / EXECUTION', file: 'V5_PHENOLOGY_FINAL_READY_390.png' },
  { label: '1440 · SERVICE BLOCKED', file: 'V5_PHENOLOGY_FINAL_BLOCKED_SERVICE_1440.png' },
  { label: '390 · SERVICE BLOCKED', file: 'V5_PHENOLOGY_FINAL_BLOCKED_SERVICE_390.png' },
  { label: '1440 · RESULT HANDOFF', file: 'V5_PHENOLOGY_FINAL_RESULT_1440.png' },
  { label: '390 · RESULT HANDOFF', file: 'V5_PHENOLOGY_FINAL_RESULT_390.png' },
  { label: '1440 · MISSING SCOPE', file: 'V5_PHENOLOGY_FINAL_MISSING_SCOPE_1440.png' },
  { label: '390 · MISSING SCOPE', file: 'V5_PHENOLOGY_FINAL_MISSING_SCOPE_390.png' },
]
const family = [
  { label: 'RGB · READY 1440', file: 'V5_M3M_FINAL_RGB_READY_AUTO_1440.png', root: regressionRoot },
  { label: 'RGB · USER RANGE 390', file: 'V5_M3M_FINAL_RGB_USER_RANGE_390.png', root: regressionRoot },
  { label: 'RGB · INVALID 1440', file: 'V5_M3M_FINAL_RGB_INVALID_1440.png', root: regressionRoot },
  { label: 'M3M · FAIL CLOSED 1440', file: 'V5_M3M_FINAL_AUTO_1440.png', root: regressionRoot },
  { label: 'M3M · USER RANGE 390', file: 'V5_M3M_FINAL_USER_RANGE_390.png', root: regressionRoot },
  { label: 'M3M · INVALID + BAND BLOCK 1440', file: 'V5_M3M_FINAL_USER_RANGE_INVALID_1440.png', root: regressionRoot },
  { label: 'Cultivation · READY 1440', file: 'V5_CULTIVATION_FINAL_READY_1440.png', root: cultivationRoot },
  { label: 'Cultivation · RESULT 390', file: 'V5_CULTIVATION_FINAL_RESULT_390.png', root: cultivationRoot },
  { label: 'Cultivation · MISSING SCOPE 1440', file: 'V5_CULTIVATION_FINAL_MISSING_SCOPE_1440.png', root: cultivationRoot },
]

async function asDataUrl(item) {
  const source = item.absolutePath || path.join(item.root || screenshotRoot, item.file)
  return `data:image/png;base64,${(await readFile(source)).toString('base64')}`
}

async function render(browser, { file, title, subtitle, items, columns, width, frameHeight, blur = false, thumbnail = false }) {
  const hydrated = await Promise.all(items.map(async item => ({ ...item, src: await asDataUrl(item) })))
  const rows = Math.ceil(items.length / columns)
  const height = 92 + rows * (frameHeight + 48) + (rows - 1) * 14 + 24
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:22px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:16px}h1{font-size:21px;margin:0}header span{color:#647a7f;font-size:12px}
      main{display:grid;gap:14px;grid-template-columns:repeat(${columns},minmax(0,1fr))}article{background:#fff;border:1px solid #ccdadd;border-radius:10px;box-shadow:0 2px 8px rgba(18,52,58,.05);overflow:hidden}
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;height:38px;justify-content:space-between;padding:0 11px}.label strong{font-size:12px}.label small{color:#73878b;font-size:9px;max-width:52%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .frame{align-items:center;background:#f6f9f9;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden;padding:${thumbnail ? 10 : 0}px}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:${thumbnail ? '30%' : '100%'};max-width:100%;object-fit:contain;transform:${blur ? 'scale(1.025)' : 'none'};width:${thumbnail ? '30%' : '100%'}}
    </style></head><body><header><h1>${title}</h1><span>${subtitle}</span></header><main>${hydrated.map(item => `<article><div class="label"><strong>${item.label}</strong><small>${item.file}</small></div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, file), animations: 'disabled' })
  } finally { await page.close() }
}

async function renderThumbnailMatrix(browser) {
  const hydrated = await Promise.all(responsive.map(async item => ({ ...item, src: await asDataUrl(item) })))
  const page = await browser.newPage({ viewport: { width: 2000, height: 500 }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:20px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:14px}h1{font-size:20px;margin:0}header span{color:#647a7f;font-size:11px}
      main{align-items:flex-start;display:flex;flex-wrap:nowrap;gap:12px}article{background:#fff;border:1px solid #ccdadd;border-radius:9px;box-shadow:0 2px 8px rgba(18,52,58,.05);flex:0 0 auto;overflow:hidden;width:max-content}
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;font-size:11px;font-weight:700;height:34px;padding:0 9px}.frame{align-items:center;background:#f6f9f9;display:flex;justify-content:center;padding:8px}.frame img{display:block;object-fit:contain}
    </style></head><body><header><h1>Phenology V5 · Exact 30% Matrix</h1><span>tight composition · source pixel dimensions × 0.30</span></header><main>${hydrated.map(item => `<article><div class="label">${item.label}</div><div class="frame"><img src="${item.src}" alt="${item.label}" width="${Math.round(item.sourceWidth * .3)}" height="${Math.round(item.sourceHeight * .3)}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    const contentSize = await page.evaluate(() => {
      const main = document.querySelector('main').getBoundingClientRect()
      return { width: Math.ceil(main.right + 20), height: Math.ceil(document.body.scrollHeight) }
    })
    await page.setViewportSize(contentSize)
    await page.screenshot({ path: path.join(visualRoot, 'V5_PHENOLOGY_FINAL_30_PERCENT_MATRIX.png'), animations: 'disabled' })
  } finally { await page.close() }
}

async function compare1440(browser) {
  const before = await asDataUrl({ absolutePath: accepted1440 })
  const after = await asDataUrl({ file: 'V5_PHENOLOGY_FINAL_READY_1440.png' })
  const page = await browser.newPage({ viewport: { width: 10, height: 10 } })
  try {
    return await page.evaluate(async ({ before, after }) => {
      const load = src => new Promise((resolve, reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = src })
      const [a, b] = await Promise.all([load(before), load(after)])
      if (a.naturalWidth !== b.naturalWidth || a.naturalHeight !== b.naturalHeight) return { sameDimensions: false }
      const canvas = document.createElement('canvas')
      canvas.width = a.naturalWidth; canvas.height = a.naturalHeight
      const context = canvas.getContext('2d', { willReadFrequently: true })
      context.drawImage(a, 0, 0)
      const first = context.getImageData(0, 0, canvas.width, canvas.height).data
      context.clearRect(0, 0, canvas.width, canvas.height); context.drawImage(b, 0, 0)
      const second = context.getImageData(0, 0, canvas.width, canvas.height).data
      let changedPixels = 0; let absoluteDelta = 0
      for (let index = 0; index < first.length; index += 4) {
        const delta = Math.abs(first[index] - second[index]) + Math.abs(first[index + 1] - second[index + 1]) + Math.abs(first[index + 2] - second[index + 2])
        if (delta > 12) changedPixels += 1
        absoluteDelta += delta
      }
      const pixels = canvas.width * canvas.height
      return { sameDimensions: true, width: canvas.width, height: canvas.height, changedPixels, changedPixelRatio: changedPixels / pixels, meanAbsoluteChannelDelta: absoluteDelta / (pixels * 3) }
    }, { before, after })
  } finally { await page.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  const subtitle = 'production component · truth-safe state · reduced motion'
  await render(browser, { file: 'V5_PHENOLOGY_FINAL_RESPONSIVE_MATRIX.png', title: 'Phenology V5 · Responsive Matrix', subtitle, items: responsive, columns: 3, width: 1800, frameHeight: 360 })
  await render(browser, { file: 'V5_PHENOLOGY_FINAL_STATE_MATRIX.png', title: 'Phenology V5 · State Matrix', subtitle, items: states, columns: 3, width: 1800, frameHeight: 360 })
  await renderThumbnailMatrix(browser)
  await render(browser, { file: 'V5_PHENOLOGY_FINAL_BLUR_MATRIX.png', title: 'Phenology V5 · Blur Structure Matrix', subtitle, items: [responsive[1], responsive[4], states[2], states[5]], columns: 2, width: 1600, frameHeight: 420, blur: true })
  await render(browser, { file: 'V5_PHENOLOGY_FINAL_RGB_M3M_CULTIVATION_REGRESSION_MATRIX.png', title: 'Accepted Professional Tools · Shared Regression', subtitle: 'RGB · M3M · Cultivation', items: family, columns: 3, width: 1800, frameHeight: 360 })
  await render(browser, { file: 'V5_PHENOLOGY_FINAL_1440_BEFORE_AFTER.png', title: 'Phenology 1440 · Accepted Direction vs Finalization', subtitle: 'architecture frozen · responsive/state evidence only', items: [{ label: 'Before · Human-accepted direction', file: 'accepted-1440.png', absolutePath: accepted1440 }, { label: 'After · finalization candidate', file: 'V5_PHENOLOGY_FINAL_READY_1440.png' }], columns: 2, width: 1800, frameHeight: 520 })
  const comparison = await compare1440(browser)
  await writeFile(path.join(artifactRoot, 'runtime', 'phenology-1440-before-after.json'), `${JSON.stringify(comparison, null, 2)}\n`, 'utf8')
  if (!comparison.sameDimensions || comparison.changedPixelRatio > 0.02) throw new Error(`Material 1440 drift: ${JSON.stringify(comparison)}`)
} finally { await browser.close() }
console.log('V5_PHENOLOGY_FINALIZATION_BOARDS=PASS')
