/** TEST ONLY: builds the entry-experience visual review boards from captured PNGs. */
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
import { chromium } from 'playwright'

const runtimeRoot = path.resolve('..', 'entry_experience_runtime')
const baselineRoot = path.join(runtimeRoot, 'baseline', 'screenshots')
const finalRoot = path.join(runtimeRoot, 'final', 'screenshots')
const outputRoot = path.join(runtimeRoot, 'boards')
await mkdir(outputRoot, { recursive: true })

const baseline = file => path.join(baselineRoot, file)
const final = file => path.join(finalRoot, file)

const boards = [
  {
    file: 'ENTRY_EXPERIENCE_BASELINE_1440_MATRIX.png', title: '入口体验基线 · 1440', columns: 2,
    items: [
      ['Login', baseline('ENTRY_BASELINE_LOGIN_1440.png')],
      ['Auth Error', baseline('ENTRY_BASELINE_AUTH_ERROR_1440.png')],
      ['Unauthorized', baseline('ENTRY_BASELINE_UNAUTHORIZED_1440.png')],
      ['Auth Loading', baseline('ENTRY_BASELINE_AUTH_LOADING_1440.png')],
    ],
  },
  {
    file: 'ENTRY_EXPERIENCE_BASELINE_390_MATRIX.png', title: '入口体验基线 · 390', columns: 3,
    items: [
      ['Login', baseline('ENTRY_BASELINE_LOGIN_390.png')],
      ['Auth Error', baseline('ENTRY_BASELINE_AUTH_ERROR_390.png')],
      ['Unauthorized', baseline('ENTRY_BASELINE_UNAUTHORIZED_390.png')],
    ],
  },
  {
    file: 'ENTRY_EXPERIENCE_BEFORE_AFTER_1440.png', title: '入口体验 · 1440 前后对照', columns: 2,
    items: [
      ['Login · Before', baseline('ENTRY_BASELINE_LOGIN_1440.png')],
      ['Login · After', final('ENTRY_LOGIN_1440.png')],
      ['Auth Error · Before', baseline('ENTRY_BASELINE_AUTH_ERROR_1440.png')],
      ['Auth Error · After', final('ENTRY_AUTH_ERROR_1440.png')],
      ['Unauthorized · Before', baseline('ENTRY_BASELINE_UNAUTHORIZED_1440.png')],
      ['Unauthorized · After', final('ENTRY_UNAUTHORIZED_1440.png')],
    ],
  },
  {
    file: 'ENTRY_EXPERIENCE_390_MATRIX.png', title: '入口体验最终候选 · 390', columns: 4,
    items: [
      ['Login', final('ENTRY_LOGIN_390.png')],
      ['Auth Error', final('ENTRY_AUTH_ERROR_390.png')],
      ['Session Expired', final('ENTRY_FINAL_SESSION_EXPIRED_390.png')],
      ['Unauthorized', final('ENTRY_UNAUTHORIZED_390.png')],
    ],
  },
  {
    file: 'ENTRY_EXPERIENCE_STATE_MATRIX.png', title: '入口体验真实状态矩阵', columns: 3,
    items: [
      ['Login', final('ENTRY_LOGIN_1440.png')],
      ['Invalid Credentials', final('ENTRY_FINAL_INVALID_CREDENTIALS_1440.png')],
      ['Service Unavailable', final('ENTRY_AUTH_ERROR_1440.png')],
      ['Session Expired', final('ENTRY_FINAL_SESSION_EXPIRED_1440.png')],
      ['Auth Restoring', final('ENTRY_FINAL_AUTH_LOADING_1440.png')],
      ['Unauthorized', final('ENTRY_UNAUTHORIZED_1440.png')],
    ],
  },
  {
    file: 'ENTRY_EXPERIENCE_30_PERCENT.png', title: '入口体验 · 30% 缩略结构检查', columns: 2, imageStyle: 'width:30%;margin:auto;',
    items: [
      ['Login', final('ENTRY_LOGIN_1440.png')],
      ['Auth Error', final('ENTRY_AUTH_ERROR_1440.png')],
      ['Unauthorized', final('ENTRY_UNAUTHORIZED_1440.png')],
      ['Assistant Continuity', final('ENTRY_FINAL_ASSISTANT_CONTINUITY_1440.png')],
    ],
  },
  {
    file: 'ENTRY_EXPERIENCE_BLUR.png', title: '入口体验 · 模糊层级检查', columns: 2, imageStyle: 'filter:blur(8px);',
    items: [
      ['Login', final('ENTRY_LOGIN_1440.png')],
      ['Auth Error', final('ENTRY_AUTH_ERROR_1440.png')],
      ['Unauthorized', final('ENTRY_UNAUTHORIZED_1440.png')],
      ['Assistant Continuity', final('ENTRY_FINAL_ASSISTANT_CONTINUITY_1440.png')],
    ],
  },
  {
    file: 'ENTRY_TO_ASSISTANT_CONTINUITY.png', title: 'Entry → Assistant 品牌连续性', columns: 2,
    items: [
      ['登录前 · Entry', final('ENTRY_LOGIN_1440.png')],
      ['登录后 · Assistant（冻结源）', final('ENTRY_FINAL_ASSISTANT_CONTINUITY_1440.png')],
    ],
  },
]

const browser = await chromium.launch({ headless: true })
try {
  for (const board of boards) {
    const items = await Promise.all(board.items.map(async ([label, file]) => ({
      label,
      data: `data:image/png;base64,${(await readFile(file)).toString('base64')}`,
    })))
    const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><style>
      *{box-sizing:border-box}body{margin:0;padding:28px;background:#f3f7f7;color:#17242d;font:14px "Microsoft YaHei",system-ui,sans-serif}
      h1{font-size:22px;margin:0 0 20px}.grid{display:grid;grid-template-columns:repeat(${board.columns},minmax(0,1fr));gap:18px;align-items:start}
      figure{margin:0;background:#fff;border:1px solid #dce6e7;border-radius:12px;overflow:hidden;box-shadow:0 1px 2px rgba(23,36,45,.04)}
      figcaption{border-bottom:1px solid #e1e9ea;color:#284b52;font-weight:700;padding:10px 12px}img{display:block;height:auto;width:100%;${board.imageStyle || ''}}
    </style><body><h1>${board.title}</h1><main class="grid">${items.map(item => `<figure><figcaption>${item.label}</figcaption><img src="${item.data}"></figure>`).join('')}</main></body></html>`
    const htmlPath = path.join(outputRoot, board.file.replace(/\.png$/, '.html'))
    await writeFile(htmlPath, html, 'utf8')
    const page = await browser.newPage({ viewport: { width: board.columns === 4 ? 1800 : 1600, height: 1000 }, deviceScaleFactor: 1 })
    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: 'load' })
    await page.screenshot({ path: path.join(outputRoot, board.file), fullPage: true, animations: 'disabled' })
    await page.close()
    console.log(`ENTRY_BOARD=${board.file}`)
  }
} finally {
  await browser.close()
}
