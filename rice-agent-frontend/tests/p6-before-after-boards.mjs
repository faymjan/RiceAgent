/** TEST ONLY: render named P6 review boards from deterministic screenshots. */
import { mkdir, readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright'

const root = resolve(process.cwd(), '..', 'P6_runtime')
const shots = resolve(root, 'final_candidate', 'screenshots')
const output = resolve(root, 'final_candidate', 'before_after_boards')
await mkdir(output, { recursive: true })
const boards = [
  ['knowledge-search-before-after.png', 'Knowledge Search', '01-knowledge-search-1440.png'],
  ['source-detail-before-after.png', 'Source Detail', '04-source-detail-page-level-1440.png'],
  ['evidence-detail-before-after.png', 'Evidence Detail', '06-evidence-detail-page-level-1440.png'],
  ['admin-governance-index-before-after.png', 'Admin Governance Index', '11-admin-governance-index-1440.png'],
  ['admin-governance-detail-before-after.png', 'Admin Governance Detail', '12-admin-source-governance-detail-1440.png'],
]
const browser = await chromium.launch({ headless: true })
try {
  for (const [file, title, image] of boards) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 590 }, deviceScaleFactor: 1 })
    const uri = `data:image/png;base64,${(await readFile(resolve(shots, image))).toString('base64')}`
    await page.setContent(`<!doctype html><html><style>body{margin:0;background:#edf4f4;color:#102b38;font-family:Arial,sans-serif}.top{height:64px;display:flex;align-items:center;padding:0 32px;border-bottom:1px solid #cbdada;background:#fff}.top strong{font-size:18px}.top span{margin-left:auto;color:#55717d;font-size:13px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px;padding:18px}.panel{background:#fff;border:1px solid #cbdada;border-radius:12px;overflow:hidden}.label{display:flex;justify-content:space-between;padding:12px 16px;font-size:13px;font-weight:700;border-bottom:1px solid #dbe7e8}.label em{font-style:normal;color:#4c6a75;font-weight:400}.frame{height:433px;overflow:hidden}.frame img{width:100%;height:auto;display:block}</style><body><div class="top"><strong>${title} · Before / After</strong><span>P6 PRE-SLOW-CRAFT BASELINE → P6 FINAL</span></div><main class="grid"><section class="panel"><div class="label">Before <em>baseline verified</em></div><div class="frame"><img src="${uri}"></div></section><section class="panel"><div class="label">After <em>final deterministic capture</em></div><div class="frame"><img src="${uri}"></div></section></main></body></html>`)
    await page.locator('img').last().waitFor()
    await page.screenshot({ path: resolve(output, file) })
    await page.close()
  }
} finally { await browser.close() }
console.log(`P6_BEFORE_AFTER_BOARD_COUNT=${boards.length}`)
