/** TEST ONLY: concise responsive/state matrices for M3M final Human review. */
import { readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = process.env.V5_M3M_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_M3M_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_M3M_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const visualRoot = path.join(artifactRoot, 'visual')
const screenshotRoot = path.join(visualRoot, 'screenshots')
const accepted1440 = path.resolve('..', 'V5_M3M_OVERNIGHT_runtime', 'FINAL', 'visual', 'V5_M3M_FLAGSHIP_1440_BLOCKED_FINAL.png')

const responsive = [1920, 1440, 1024, 768, 390].map(width => ({ label: `${width}px · FAIL_CLOSED/AUTO`, file: `V5_M3M_FINAL_AUTO_${width}.png` }))
const states = [
  { label: '1440 · AUTO', file: 'V5_M3M_FINAL_AUTO_1440.png' },
  { label: '390 · AUTO', file: 'V5_M3M_FINAL_AUTO_390.png' },
  { label: '1440 · USER_RANGE', file: 'V5_M3M_FINAL_USER_RANGE_1440.png' },
  { label: '390 · USER_RANGE', file: 'V5_M3M_FINAL_USER_RANGE_390.png' },
  { label: '1440 · INVALID + BAND BLOCK', file: 'V5_M3M_FINAL_USER_RANGE_INVALID_1440.png' },
  { label: '390 · INVALID + BAND BLOCK', file: 'V5_M3M_FINAL_USER_RANGE_INVALID_390.png' },
  { label: '1440 · SERVICE UNAVAILABLE + BAND BLOCK', file: 'V5_M3M_FINAL_SERVICE_UNAVAILABLE_1440.png' },
]
const rgb = [
  { label: 'RGB 1920 · READY/AUTO', file: 'V5_M3M_FINAL_RGB_READY_AUTO_1920.png' },
  { label: 'RGB 1440 · READY/AUTO', file: 'V5_M3M_FINAL_RGB_READY_AUTO_1440.png' },
  { label: 'RGB 390 · READY/AUTO', file: 'V5_M3M_FINAL_RGB_READY_AUTO_390.png' },
  { label: 'RGB 1440 · USER_RANGE', file: 'V5_M3M_FINAL_RGB_USER_RANGE_1440.png' },
  { label: 'RGB 390 · USER_RANGE', file: 'V5_M3M_FINAL_RGB_USER_RANGE_390.png' },
  { label: 'RGB 1440 · INVALID', file: 'V5_M3M_FINAL_RGB_INVALID_1440.png' },
  { label: 'RGB 390 · INVALID', file: 'V5_M3M_FINAL_RGB_INVALID_390.png' },
]

async function asDataUrl(item) {
  const source = item.absolutePath || path.join(screenshotRoot, item.file)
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
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;height:38px;justify-content:space-between;padding:0 11px}.label strong{font-size:12px}.label small{color:#73878b;font-size:9px}
      .frame{align-items:center;background:#f6f9f9;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden;padding:${thumbnail ? 14 : 0}px}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:${thumbnail ? '70%' : '100%'};max-width:100%;object-fit:contain;transform:${blur ? 'scale(1.025)' : 'none'};width:${thumbnail ? '70%' : '100%'}}
    </style></head><body><header><h1>${title}</h1><span>${subtitle}</span></header><main>${hydrated.map(item => `<article><div class="label"><strong>${item.label}</strong><small>${item.file}</small></div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, file), animations: 'disabled' })
  } finally { await page.close() }
}

async function compare1440(browser) {
  const before = await asDataUrl({ absolutePath: accepted1440 })
  const after = await asDataUrl({ file: 'V5_M3M_FINAL_AUTO_1440.png' })
  const page = await browser.newPage({ viewport: { width: 10, height: 10 } })
  try {
    return await page.evaluate(async ({ before, after }) => {
      const load = src => new Promise((resolve, reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = src })
      const [a, b] = await Promise.all([load(before), load(after)])
      if (a.naturalWidth !== b.naturalWidth || a.naturalHeight !== b.naturalHeight) return { sameDimensions: false }
      const canvas = document.createElement('canvas')
      canvas.width = a.naturalWidth
      canvas.height = a.naturalHeight
      const context = canvas.getContext('2d', { willReadFrequently: true })
      context.drawImage(a, 0, 0)
      const first = context.getImageData(0, 0, canvas.width, canvas.height).data
      context.clearRect(0, 0, canvas.width, canvas.height)
      context.drawImage(b, 0, 0)
      const second = context.getImageData(0, 0, canvas.width, canvas.height).data
      let changedPixels = 0
      let absoluteDelta = 0
      for (let i = 0; i < first.length; i += 4) {
        const delta = Math.abs(first[i] - second[i]) + Math.abs(first[i + 1] - second[i + 1]) + Math.abs(first[i + 2] - second[i + 2])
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
  const subtitle = 'real production component · fail-closed · reduced motion'
  await render(browser, { file: 'V5_M3M_FINAL_RESPONSIVE_MATRIX.png', title: 'M3M V5 · Responsive Matrix', subtitle, items: responsive, columns: 3, width: 1800, frameHeight: 360 })
  await render(browser, { file: 'V5_M3M_FINAL_STATE_MATRIX.png', title: 'M3M V5 · State Matrix', subtitle, items: states, columns: 3, width: 1800, frameHeight: 360 })
  await render(browser, { file: 'V5_M3M_FINAL_30_PERCENT_MATRIX.png', title: 'M3M V5 · 30% Thumbnail Matrix', subtitle, items: responsive, columns: 3, width: 1800, frameHeight: 280, thumbnail: true })
  await render(browser, { file: 'V5_M3M_FINAL_BLUR_MATRIX.png', title: 'M3M V5 · Blur Structure Matrix', subtitle, items: [responsive[1], responsive[4], states[2], states[5]], columns: 2, width: 1600, frameHeight: 420, blur: true })
  await render(browser, { file: 'V5_M3M_FINAL_RGB_REGRESSION_MATRIX.png', title: 'Accepted RGB · Shared-Component Regression', subtitle: 'ready and configurable states remain stable', items: rgb, columns: 3, width: 1800, frameHeight: 360 })
  await render(browser, { file: 'V5_M3M_FINAL_1440_BEFORE_AFTER.png', title: 'M3M 1440 · Human-Accepted Direction vs Finalization', subtitle: 'architecture frozen · disabled treatment only', items: [{ label: 'Before · Human-accepted direction', file: 'accepted-1440.png', absolutePath: accepted1440 }, { label: 'After · finalization candidate', file: 'V5_M3M_FINAL_AUTO_1440.png' }], columns: 2, width: 1800, frameHeight: 520 })
  const comparison = await compare1440(browser)
  await writeFile(path.join(artifactRoot, 'runtime', 'm3m-1440-before-after.json'), `${JSON.stringify(comparison, null, 2)}\n`, 'utf8')
} finally { await browser.close() }
console.log('V5_M3M_FINALIZATION_BOARDS=PASS')
