/** TEST ONLY: V5 Variant D human-review comparison boards. */
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const repoRoot = path.resolve('..')
const previousVisual = path.join(repoRoot, '_v5_flagship_layout_handoff_20260829', 'visual')
const outputRoot = path.join(repoRoot, 'V5_VARIANT_D_runtime', 'visual')
const panels = [
  { label: 'Baseline', note: 'Pre-V4 reference', file: path.join(previousVisual, 'V5-baseline-rgb-1440.png') },
  { label: 'V4.1', note: 'Human visual review: FAIL', file: path.join(previousVisual, 'V5-v4-1-rgb-1440.png') },
  { label: 'Variant A', note: 'Strongest V5 foundation', file: path.join(previousVisual, 'V5-variant-A-rgb-1440.png') },
  { label: 'Variant D', note: 'A + lightweight stages + on-demand sidecar principle', file: path.join(outputRoot, 'V5_VARIANT_D_RGB_1440_READY.png') },
]

async function dataUrl(file) { return `data:image/png;base64,${(await readFile(file)).toString('base64')}` }

async function render(browser, { file, panelWidth, imageHeight, blur = false, title }) {
  const gap = 16
  const padding = 24
  const width = padding * 2 + panelWidth * panels.length + gap * (panels.length - 1)
  const height = imageHeight + 128
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    const items = await Promise.all(panels.map(async panel => ({ ...panel, src: await dataUrl(panel.file) })))
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:${padding}px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:16px}h1{font-size:21px;letter-spacing:-.01em;margin:0}header span{color:#63787d;font-size:12px}
      main{display:flex;gap:${gap}px}article{background:#fff;border:1px solid #cfdbdd;border-radius:10px;box-shadow:0 2px 8px rgba(22,57,63,.05);overflow:hidden;width:${panelWidth}px}
      .label{align-items:center;border-bottom:1px solid #dce5e7;display:flex;height:50px;justify-content:space-between;padding:0 12px}.label strong{font-size:14px}.label small{color:#697d82;font-size:10px}
      .frame{height:${imageHeight}px;overflow:hidden;width:${panelWidth}px}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:${imageHeight}px;object-fit:fill;transform:${blur ? 'scale(1.025)' : 'none'};transform-origin:center;width:${panelWidth}px}
      article:last-child{border-color:#83cfd1;box-shadow:0 0 0 2px rgba(0,174,181,.12)}article:last-child .label{box-shadow:inset 0 -2px 0 #00aeb5}
    </style></head><body><header><h1>${title}</h1><span>真实 1440 RGB production component · Human review candidate</span></header><main>${items.map(item => `<article><div class="label"><strong>${item.label}</strong><small>${item.note}</small></div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(outputRoot, file), animations: 'disabled' })
  } finally { await page.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  await render(browser, { file: 'V5_VARIANT_D_COMPARISON_1440.png', panelWidth: 640, imageHeight: 400, title: 'V5 Variant D · Flagship Convergence Comparison' })
  await render(browser, { file: 'V5_VARIANT_D_BLUR_TEST.png', panelWidth: 432, imageHeight: 270, blur: true, title: 'V5 Variant D · Blur / Visual Center Test' })
  await render(browser, { file: 'V5_VARIANT_D_THUMBNAIL_30.png', panelWidth: 432, imageHeight: 270, title: 'V5 Variant D · 30% Thumbnail Hierarchy Test' })
} finally { await browser.close() }
console.log('V5_VARIANT_D_BOARDS=PASS')
