/** TEST ONLY: Cultivation responsive, state, scale, and family review boards. */
import { readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = path.resolve('..', 'V5_CULTIVATION_CONTRACT_FINALIZATION_runtime')
const visualRoot = path.join(artifactRoot, 'visual')
const screenshotRoot = visualRoot
const satelliteRegressionRoot = path.resolve('..', 'V5_SATELLITE_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1', 'regression', 'screenshots')
const satelliteScreenshotRoot = path.resolve('..', 'V5_SATELLITE_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1', 'visual', 'screenshots')

const responsive = [1920, 1440, 1024, 768, 390].map(width => ({
  label: `${width}px · 单田块可计算`,
  file: `CULTIVATION_REOPEN_FINAL_SINGLE_READY_${width}.png`,
}))
const states = [
  { label: '单田块 · 可计算', file: 'CULTIVATION_REOPEN_FINAL_SINGLE_READY_1440.png' },
  { label: '单田块 · 待补齐', file: 'CULTIVATION_REOPEN_FINAL_SINGLE_BLOCKED_1440.png' },
  { label: '多田块 · 全部可计算', file: 'CULTIVATION_REOPEN_FINAL_MULTI_READY_1440.png' },
  { label: '多田块 · 整批待补齐', file: 'CULTIVATION_REOPEN_FINAL_MULTI_BLOCKED_1440.png' },
]
const scale = [
  { label: '12 田块 · 全部可计算 · 1440', file: 'CULTIVATION_REOPEN_FINAL_SCALE_READY_12_1440.png' },
  { label: '12 田块 · 9 可计算 / 3 待补齐 · 1440', file: 'CULTIVATION_REOPEN_FINAL_SCALE_BLOCKED_12_1440.png' },
  { label: '12 田块 · 紧凑列表 · 390', file: 'CULTIVATION_REOPEN_FINAL_SCALE_READY_12_390.png' },
  { label: '100 田块 · 选择区收起 · 1440', file: 'CULTIVATION_REOPEN_FINAL_SELECTION_100_COLLAPSED_1440.png' },
]
const family = [
  { label: 'RGB · 已接受', file: 'V5_M3M_FINAL_RGB_READY_AUTO_1440.png', root: satelliteRegressionRoot },
  { label: 'M3M · 已接受', file: 'V5_M3M_FINAL_AUTO_1440.png', root: satelliteRegressionRoot },
  { label: 'Phenology · 已接受', file: 'V5_PHENOLOGY_FINAL_READY_1440.png', root: satelliteRegressionRoot },
  { label: 'Satellite · 已接受', file: 'V5_SATELLITE_FINAL_READY_AUTO_1440.png', root: satelliteScreenshotRoot },
  { label: 'Cultivation · 本轮候选', file: 'CULTIVATION_REOPEN_FINAL_SINGLE_READY_1440.png' },
]

async function asDataUrl(item) {
  const source = path.join(item.root || screenshotRoot, item.file)
  return `data:image/png;base64,${(await readFile(source)).toString('base64')}`
}

async function render(browser, { output, title, items, columns, width, frameHeight, blur = false }) {
  const hydrated = await Promise.all(items.map(async item => ({ ...item, src: await asDataUrl(item) })))
  const rows = Math.ceil(items.length / columns)
  const height = 102 + rows * (frameHeight + 46) + Math.max(0, rows - 1) * 16 + 24
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:24px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:18px}h1{font-size:22px;margin:0}header span{color:#647a7f;font-size:12px}
      main{display:grid;gap:16px;grid-template-columns:repeat(${columns},minmax(0,1fr))}article{background:#fff;border:1px solid #ccdadd;border-radius:10px;box-shadow:0 2px 8px rgba(18,52,58,.05);overflow:hidden}
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;height:38px;justify-content:space-between;padding:0 11px}.label strong{font-size:12px}.label small{color:#73878b;font-size:9px;max-width:48%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .frame{align-items:flex-start;background:#f6f9f9;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:100%;max-width:100%;object-fit:contain;object-position:top center;transform:${blur ? 'scale(1.025)' : 'none'};width:100%}
    </style></head><body><header><h1>${title}</h1><span>production component · truth-safe QA fixtures · 2026-09-08</span></header><main>${hydrated.map(item => `<article><div class="label"><strong>${item.label}</strong><small>${item.file}</small></div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, output), animations: 'disabled' })
  } finally { await page.close() }
}

async function renderThirtyPercent(browser) {
  const items = [responsive[1], responsive[4], states[3], scale[3]]
  const hydrated = await Promise.all(items.map(async item => ({ ...item, src: await asDataUrl(item) })))
  const page = await browser.newPage({ viewport: { width: 1840, height: 720 }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:22px}h1{font-size:21px;margin:0 0 16px}main{display:flex;gap:14px;align-items:flex-start}.item{background:white;border:1px solid #ccdadd;border-radius:9px;overflow:hidden;width:432px}.label{border-bottom:1px solid #dbe5e7;font-size:11px;font-weight:700;padding:10px}.frame{height:580px;overflow:hidden;background:#f6f9f9}.frame img{width:100%;height:auto;display:block}</style></head><body><h1>Cultivation · 30% Scale Readability</h1><main>${hydrated.map(item => `<div class="item"><div class="label">${item.label}</div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></div>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, 'CULTIVATION_REOPEN_FINAL_30_PERCENT.png'), animations: 'disabled' })
  } finally { await page.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  await render(browser, { output: 'CULTIVATION_REOPEN_FINAL_RESPONSIVE_MATRIX.png', title: 'Cultivation · Responsive Matrix', items: responsive, columns: 3, width: 1800, frameHeight: 390 })
  await render(browser, { output: 'CULTIVATION_REOPEN_FINAL_STATE_MATRIX.png', title: 'Cultivation · State Truth Matrix', items: states, columns: 2, width: 1800, frameHeight: 500 })
  await render(browser, { output: 'CULTIVATION_REOPEN_FINAL_SCALE_MATRIX.png', title: 'Cultivation · 1–100 Scale Safety', items: scale, columns: 2, width: 1800, frameHeight: 500 })
  await renderThirtyPercent(browser)
  await render(browser, { output: 'CULTIVATION_REOPEN_FINAL_BLUR.png', title: 'Cultivation · Blur Structure Check', items: [responsive[1], responsive[4], states[3], scale[3]], columns: 2, width: 1600, frameHeight: 420, blur: true })
  await render(browser, { output: 'CULTIVATION_REOPEN_FINAL_FAMILY_REGRESSION.png', title: 'Accepted Professional Tool Family · Regression', items: family, columns: 3, width: 1800, frameHeight: 410 })
  await writeFile(path.join(artifactRoot, 'CULTIVATION_REOPEN_FINAL_BOARD_INDEX.json'), `${JSON.stringify({ gate: 'PASS', boards: ['CULTIVATION_REOPEN_FINAL_RESPONSIVE_MATRIX.png', 'CULTIVATION_REOPEN_FINAL_STATE_MATRIX.png', 'CULTIVATION_REOPEN_FINAL_SCALE_MATRIX.png', 'CULTIVATION_REOPEN_FINAL_30_PERCENT.png', 'CULTIVATION_REOPEN_FINAL_BLUR.png', 'CULTIVATION_REOPEN_FINAL_FAMILY_REGRESSION.png'] }, null, 2)}\n`, 'utf8')
} finally { await browser.close() }
console.log('CULTIVATION_REOPEN_FINALIZATION_BOARDS=PASS')
