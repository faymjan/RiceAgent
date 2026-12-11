/** TEST ONLY: Satellite 1440 human-review boards. */
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = process.env.V5_SATELLITE_ARTIFACT_ROOT ? path.resolve(process.env.V5_SATELLITE_ARTIFACT_ROOT) : path.resolve('..', 'V5_SATELLITE_FLAGSHIP_runtime', 'ITERATION_1')
const visualRoot = path.join(artifactRoot, 'visual')
const screenshotRoot = path.join(visualRoot, 'screenshots')
const baseline = path.resolve('..', 'P5_runtime', 'final_candidate', 'screenshots', '10-satellite-ready-1440.png')

async function dataUrl(file) { return `data:image/png;base64,${(await readFile(file)).toString('base64')}` }

async function board(browser, { file, title, subtitle, items, width, height, imageWidth = null, imageHeight = null, blur = false }) {
  const hydrated = await Promise.all(items.map(async item => ({ ...item, src: await dataUrl(item.path) })))
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:22px}header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:16px}h1{font-size:21px;margin:0}header span{color:#647a7f;font-size:12px}main{display:grid;gap:14px;grid-template-columns:repeat(${items.length},minmax(0,1fr))}article{background:#fff;border:1px solid #ccdadd;border-radius:10px;box-shadow:0 2px 8px rgba(18,52,58,.05);overflow:hidden}.label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;height:40px;justify-content:space-between;padding:0 12px}.label strong{font-size:12px}.label small{color:#73878b;font-size:9px}.frame{align-items:flex-start;background:#f6f9f9;display:flex;height:${height - 120}px;justify-content:center;overflow:hidden;padding:12px}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:${imageHeight ? `${imageHeight}px` : '100%'};object-fit:contain;transform:${blur ? 'scale(1.025)' : 'none'};width:${imageWidth ? `${imageWidth}px` : '100%'}}
    </style></head><body><header><h1>${title}</h1><span>${subtitle}</span></header><main>${hydrated.map(item => `<article><div class="label"><strong>${item.label}</strong><small>${item.name}</small></div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, file), animations: 'disabled' })
  } finally { await page.close() }
}

const final = path.join(screenshotRoot, 'V5_SATELLITE_FLAGSHIP_1440_FINAL.png')
const blocked = path.join(screenshotRoot, 'V5_SATELLITE_FLAGSHIP_BLOCKED_SERVICE_1440.png')
const iteration1 = path.join(screenshotRoot, 'V5_SATELLITE_FLAGSHIP_1440_ITERATION_1.png')
const browser = await chromium.launch({ headless: true })
try {
  const subtitle = 'production component · real AOI boundary · no fabricated scene or map'
  await board(browser, { file: 'V5_SATELLITE_BASELINE_VS_V5_1440.png', title: 'Satellite 1440 · Baseline vs V5', subtitle, items: [{ label: 'Baseline', name: 'P5 accepted source', path: baseline }, { label: 'V5 flagship candidate', name: 'Ready 1440', path: final }], width: 1800, height: 700 })
  await board(browser, { file: 'V5_SATELLITE_30_PERCENT_THUMBNAIL.png', title: 'Satellite V5 · Exact 30% Thumbnail', subtitle, items: [{ label: 'Ready · 1440 × 900 at 30%', name: 'V5_SATELLITE_FLAGSHIP_1440_FINAL.png', path: final }], width: 520, height: 420, imageWidth: 432, imageHeight: 270 })
  await board(browser, { file: 'V5_SATELLITE_BLUR_TEST.png', title: 'Satellite V5 · Blur Structure Test', subtitle, items: [{ label: 'Ready', name: 'task focus', path: final }, { label: 'Service blocked', name: 'fail-closed hierarchy', path: blocked }], width: 1600, height: 650, blur: true })
  await board(browser, { file: 'V5_SATELLITE_ITERATION_COMPARISON.png', title: 'Satellite V5 · Point Polish', subtitle: 'iteration 1 → iteration 2 · density and product-copy correction only', items: [{ label: 'Iteration 1', name: 'execution edge clipped', path: iteration1 }, { label: 'Iteration 2 · final candidate', name: 'complete first screen', path: final }], width: 1800, height: 700 })
} finally { await browser.close() }
console.log('V5_SATELLITE_FLAGSHIP_BOARDS=PASS')
