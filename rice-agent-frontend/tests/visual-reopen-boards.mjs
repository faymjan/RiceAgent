/** TEST ONLY: generate review boards from deterministic screenshot evidence. */
import { mkdir, readFile } from 'node:fs/promises'
import { basename, resolve } from 'node:path'
import { chromium } from 'playwright'

const runtimeRoot = resolve(process.cwd(), '..', 'VISUAL_REOPEN_runtime')
const beforeDir = resolve(runtimeRoot, 'before')
const afterDir = resolve(runtimeRoot, 'screenshots')
const outputDir = resolve(runtimeRoot, 'boards')
await mkdir(outputDir, { recursive: true })

const pairs = [
  ['01-field-overview-before-after.png', '田块概览', '01-field-overview-before.png', '02-field-overview-1440.png'],
  ['02-field-data-before-after.png', '田块数据', '02-field-data-before.png', '03-field-data-1440.png'],
  ['03-results-center-before-after.png', '成果中心', '03-results-center-before.png', '06-results-center-1440.png'],
  ['04-result-detail-before-after.png', '成果详情', '04-result-detail-before.png', '07-result-detail-1440.png'],
  ['05-tools-index-before-after.png', '专业工具入口', '05-tools-index-before.png', '09-tools-index-1440.png'],
  ['06-tool-detail-before-after.png', '专业工具详情', '06-tool-detail-before.png', '12-rgb-tool-1440.png'],
]

const afterSet = [
  ['田块概览', '02-field-overview-1440.png'],
  ['田块数据', '03-field-data-1440.png'],
  ['成果中心', '06-results-center-1440.png'],
  ['成果详情', '07-result-detail-1440.png'],
  ['专业工具入口', '09-tools-index-1440.png'],
  ['专业工具详情', '12-rgb-tool-1440.png'],
]

async function dataUrl(path) {
  return `data:image/png;base64,${(await readFile(path)).toString('base64')}`
}

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1600, height: 700 }, deviceScaleFactor: 1 })

for (const [file, title, before, after] of pairs) {
  const beforeUrl = await dataUrl(resolve(beforeDir, before))
  const afterUrl = await dataUrl(resolve(afterDir, after))
  await page.setContent(`<!doctype html><html lang="zh-CN"><style>
    *{box-sizing:border-box}body{margin:0;padding:36px;background:#e8eeee;color:#132c35;font-family:Arial,'Microsoft YaHei',sans-serif}
    h1{font-size:25px;margin:0 0 24px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}.panel{background:#fff;border:1px solid #cbd9d8;border-radius:14px;box-shadow:0 8px 24px rgba(20,52,57,.08);overflow:hidden}
    .label{align-items:center;background:#f4f8f8;border-bottom:1px solid #d9e3e2;display:flex;font-size:14px;font-weight:700;justify-content:space-between;padding:13px 16px}.label small{color:#667c81;font-weight:400}
    img{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;object-position:top left}
  </style><body><h1>${title} · Visual Reopen 前后对照</h1><div class="grid"><section class="panel"><div class="label">BEFORE <small>${basename(before)}</small></div><img src="${beforeUrl}"></section><section class="panel"><div class="label">AFTER <small>${basename(after)}</small></div><img src="${afterUrl}"></section></div></body></html>`)
  await page.screenshot({ path: resolve(outputDir, file), fullPage: true, animations: 'disabled' })
}

async function overviewBoard(file, title, blur = false) {
  const cards = []
  for (const [label, image] of afterSet) cards.push({ label, image, url: await dataUrl(resolve(afterDir, image)) })
  await page.setContent(`<!doctype html><html lang="zh-CN"><style>
    *{box-sizing:border-box}body{margin:0;padding:32px;background:#e8eeee;color:#132c35;font-family:Arial,'Microsoft YaHei',sans-serif}h1{font-size:24px;margin:0 0 22px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
    .card{background:#fff;border:1px solid #cbd9d8;border-radius:12px;box-shadow:0 6px 18px rgba(20,52,57,.07);overflow:hidden}.label{border-bottom:1px solid #d9e3e2;font-size:13px;font-weight:700;padding:10px 12px}img{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;object-position:top left;${blur ? 'filter:blur(7px);transform:scale(1.03)' : ''}}
  </style><body><h1>${title}</h1><div class="grid">${cards.map(card => `<section class="card"><div class="label">${card.label}</div><img src="${card.url}" alt="${card.label}"></section>`).join('')}</div></body></html>`)
  await page.screenshot({ path: resolve(outputDir, file), fullPage: true, animations: 'disabled' })
}

await overviewBoard('07-thumbnail-structure-board.png', 'Thumbnail Structure Check · 非 Assistant 代表页面')
await overviewBoard('08-blur-hierarchy-board.png', 'Blur Hierarchy Check · 非 Assistant 代表页面', true)
await browser.close()
console.log('VISUAL_REOPEN_BOARD_COUNT=8')
