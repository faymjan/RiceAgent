/** TEST ONLY: concise human-review matrices for V5 Variant D finalization. */
import { readFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const visualRoot = path.resolve('..', 'V5_VARIANT_D_FINALIZATION_runtime', 'visual')
const screenshotRoot = path.join(visualRoot, 'screenshots')
const ready = [1920, 1440, 1024, 768, 390].map(width => ({ label: `${width}px · READY/AUTO`, file: `V5_D_RGB_READY_AUTO_${width}.png` }))
const states = [
  { label: '1440 · READY/AUTO', file: 'V5_D_RGB_READY_AUTO_1440.png' },
  { label: '390 · READY/AUTO', file: 'V5_D_RGB_READY_AUTO_390.png' },
  { label: '1440 · USER_RANGE', file: 'V5_D_RGB_USER_RANGE_1440.png' },
  { label: '390 · USER_RANGE', file: 'V5_D_RGB_USER_RANGE_390.png' },
  { label: '1440 · INVALID', file: 'V5_D_RGB_USER_RANGE_INVALID_1440.png' },
  { label: '390 · INVALID', file: 'V5_D_RGB_USER_RANGE_INVALID_390.png' },
]

async function asDataUrl(file) { return `data:image/png;base64,${(await readFile(path.join(screenshotRoot, file))).toString('base64')}` }

async function render(browser, { file, title, items, columns, width, frameHeight, blur = false, thumbnail = false }) {
  const hydrated = await Promise.all(items.map(async item => ({ ...item, src: await asDataUrl(item.file) })))
  const rows = Math.ceil(items.length / columns)
  const height = 88 + rows * (frameHeight + 48) + (rows - 1) * 14 + 24
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#eaf0f1;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:22px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin-bottom:16px}h1{font-size:21px;margin:0}header span{color:#647a7f;font-size:12px}
      main{display:grid;gap:14px;grid-template-columns:repeat(${columns},minmax(0,1fr))}article{background:#fff;border:1px solid #ccdadd;border-radius:10px;box-shadow:0 2px 8px rgba(18,52,58,.05);overflow:hidden}
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;height:38px;justify-content:space-between;padding:0 11px}.label strong{font-size:12px}.label small{color:#73878b;font-size:9px}
      .frame{align-items:center;background:#f6f9f9;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden;padding:${thumbnail ? 14 : 0}px}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:${thumbnail ? '70%' : '100%'};max-width:100%;object-fit:contain;transform:${blur ? 'scale(1.025)' : 'none'};width:${thumbnail ? '70%' : '100%'}}
    </style></head><body><header><h1>${title}</h1><span>V5 Variant D · real production component · reduced-motion</span></header><main>${hydrated.map(item => `<article><div class="label"><strong>${item.label}</strong><small>${item.file}</small></div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    await page.screenshot({ path: path.join(visualRoot, file), animations: 'disabled' })
  } finally { await page.close() }
}

const browser = await chromium.launch({ headless: true })
try {
  await render(browser, { file: 'V5_D_RESPONSIVE_MATRIX.png', title: 'V5 D · Responsive Matrix', items: ready, columns: 3, width: 1800, frameHeight: 360 })
  await render(browser, { file: 'V5_D_STATE_MATRIX.png', title: 'V5 D · State Matrix', items: states, columns: 3, width: 1800, frameHeight: 360 })
  await render(browser, { file: 'V5_D_30_PERCENT_THUMBNAIL_MATRIX.png', title: 'V5 D · 30% Thumbnail Matrix', items: ready, columns: 3, width: 1800, frameHeight: 280, thumbnail: true })
  await render(browser, { file: 'V5_D_BLUR_MATRIX.png', title: 'V5 D · Blur Structure Matrix', items: [ready[0], states[2], states[5]], columns: 3, width: 1800, frameHeight: 380, blur: true })
} finally { await browser.close() }
console.log('V5_D_FINALIZATION_BOARDS=PASS')
