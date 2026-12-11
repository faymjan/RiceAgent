/** TEST ONLY: Phenology 1440 Human Review boards. */
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = process.env.V5_PHENOLOGY_ARTIFACT_ROOT ? path.resolve(process.env.V5_PHENOLOGY_ARTIFACT_ROOT) : path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_runtime', 'ITERATION_1')
const visualRoot = path.join(artifactRoot, 'visual')
const screenshots = path.join(visualRoot, 'screenshots')
const baseline = path.resolve('..', 'P5_runtime', 'final_candidate', 'screenshots', '04-phenology-ready-1440.png')
const final = path.join(screenshots, 'V5_PHENOLOGY_FLAGSHIP_1440_FINAL.png')

const dataUrl = async file => `data:image/png;base64,${(await readFile(file)).toString('base64')}`
const browser = await chromium.launch({ headless: true })

async function renderBoard(file, title, subtitle, items, { width = 1800, frameHeight = 520, blur = false } = {}) {
  const hydrated = await Promise.all(items.map(async item => ({ ...item, src: await dataUrl(item.file) })))
  const page = await browser.newPage({ viewport: { width, height: frameHeight + 116 }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>*{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:18px}header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:13px}h1{font-size:20px;margin:0}header span{color:#647a7f;font-size:11px}main{display:grid;gap:12px;grid-template-columns:repeat(${items.length},minmax(0,1fr))}article{background:#fff;border:1px solid #ccdadd;border-radius:9px;overflow:hidden}.label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;font-size:11px;font-weight:700;height:34px;padding:0 10px}.frame{align-items:center;background:#f6f9f9;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:100%;object-fit:contain;transform:${blur ? 'scale(1.025)' : 'none'};width:100%}</style></head><body><header><h1>${title}</h1><span>${subtitle}</span></header><main>${hydrated.map(item => `<article><div class="label">${item.label}</div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, file), animations: 'disabled' })
  } finally { await page.close() }
}

async function renderThumbnail() {
  const src = await dataUrl(final)
  const page = await browser.newPage({ viewport: { width: 500, height: 344 }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html><head><style>*{box-sizing:border-box}html,body{margin:0}body{align-items:center;background:#eaf0f1;display:grid;font-family:system-ui;justify-items:center;padding:16px}h1{color:#12343a;font-size:15px;margin:0 0 10px}img{border:1px solid #ccdadd;display:block;height:270px;width:432px}</style></head><body><h1>Phenology · Exact 30% Thumbnail</h1><img src="${src}"></body></html>`)
    await page.waitForFunction(() => document.images[0]?.complete)
    await page.screenshot({ path: path.join(visualRoot, 'V5_PHENOLOGY_30_PERCENT_THUMBNAIL.png'), animations: 'disabled' })
  } finally { await page.close() }
}

try {
  await renderBoard('V5_PHENOLOGY_BASELINE_VS_V5_1440.png', 'Phenology 1440 · Baseline vs V5', 'same real workflow · structural flagship upgrade', [{ label: 'Baseline · current prediction workflow', file: baseline }, { label: 'V5 · professional temporal workbench', file: final }])
  await renderThumbnail()
  await renderBoard('V5_PHENOLOGY_BLUR_TEST.png', 'Phenology · Blur Structure Test', 'header → staged workbench → execution boundary', [{ label: 'V5 flagship · blurred hierarchy', file: final }], { width: 980, frameHeight: 610, blur: true })
  console.log('V5_PHENOLOGY_FLAGSHIP_BOARDS=PASS')
} finally { await browser.close() }
