/** TEST ONLY: review boards for the 1440 Cultivation contract reopen gate. */
import { createHash } from 'node:crypto'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = process.env.V5_CULTIVATION_REOPEN_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_CULTIVATION_REOPEN_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_CULTIVATION_REOPEN_runtime')
const visualRoot = path.join(artifactRoot, 'visual')
const runtimeRoot = path.join(artifactRoot, 'runtime')
const acceptedBaseline = path.resolve('..', 'V5_CULTIVATION_FLAGSHIP_runtime', 'FINAL', 'visual', 'V5_CULTIVATION_FLAGSHIP_1440_FINAL.png')
await Promise.all([mkdir(visualRoot, { recursive: true }), mkdir(runtimeRoot, { recursive: true })])

const states = [
  { label: '单田块 · Ready', file: 'V5_CULTIVATION_REOPEN_SINGLE_READY_1440.png' },
  { label: '单田块 · Missing sampling', file: 'V5_CULTIVATION_REOPEN_SINGLE_BLOCKED_1440.png' },
  { label: '多田块 · All ready', file: 'V5_CULTIVATION_REOPEN_MULTI_READY_1440.png' },
  { label: '多田块 · Whole batch blocked', file: 'V5_CULTIVATION_REOPEN_MULTI_BLOCKED_1440.png' },
]

async function dataUrl(absolutePath) {
  return `data:image/png;base64,${(await readFile(absolutePath)).toString('base64')}`
}

async function hydrate(items) {
  return Promise.all(items.map(async item => ({
    ...item,
    src: await dataUrl(item.absolutePath || path.join(visualRoot, item.file)),
  })))
}

async function renderBoard(browser, { output, title, subtitle, items, width, columns, frameHeight, blur = false }) {
  const hydrated = await hydrate(items)
  const rows = Math.ceil(items.length / columns)
  const height = 92 + rows * (frameHeight + 43) + Math.max(0, rows - 1) * 14 + 22
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#e9eff0;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:20px}
      header{align-items:baseline;display:flex;justify-content:space-between;margin:0 0 15px}h1{font-size:21px;letter-spacing:-.02em;margin:0}header span{color:#647a7f;font-size:11px}
      main{display:grid;gap:14px;grid-template-columns:repeat(${columns},minmax(0,1fr))}article{background:#fff;border:1px solid #c9d7da;border-radius:10px;box-shadow:0 4px 14px rgba(24,54,59,.07);overflow:hidden}
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;font-size:12px;font-weight:750;height:38px;padding:0 12px}.frame{align-items:flex-start;background:#f5f8f8;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden;padding:8px}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:100%;object-fit:contain;transform:${blur ? 'scale(1.02)' : 'none'};width:100%}
    </style></head><body><header><h1>${title}</h1><span>${subtitle}</span></header><main>${hydrated.map(item => `<article><div class="label">${item.label}</div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    return await page.screenshot({ path: path.join(visualRoot, output), animations: 'disabled' })
  } finally {
    await page.close()
  }
}

async function renderThirtyPercent(browser) {
  const hydrated = await hydrate(states)
  const natural = { width: 1440, height: 1443 }
  const scale = 0.3
  const imageWidth = Math.round(natural.width * scale)
  const imageHeight = Math.round(natural.height * scale)
  const gap = 14
  const width = 2 * imageWidth + gap + 42
  const height = 82 + 2 * (imageHeight + 34) + gap + 22
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#e9eff0;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:20px}h1{font-size:20px;margin:0 0 13px}main{display:grid;gap:${gap}px;grid-template-columns:repeat(2,${imageWidth}px)}article{background:#fff;border:1px solid #c9d7da;border-radius:8px;overflow:hidden}.label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;font-size:10px;font-weight:700;height:32px;padding:0 9px}.frame{height:${imageHeight}px;line-height:0;overflow:hidden}.frame img{display:block;height:${imageHeight}px;width:${imageWidth}px}
    </style></head><body><h1>Cultivation Contract Reopen · 30% Structure Check</h1><main>${hydrated.map(item => `<article><div class="label">${item.label}</div><div class="frame"><img src="${item.src}" alt="${item.label}"></div></article>`).join('')}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth === 1440))
    return await page.screenshot({ path: path.join(visualRoot, 'V5_CULTIVATION_REOPEN_30_PERCENT.png'), animations: 'disabled' })
  } finally {
    await page.close()
  }
}

const browser = await chromium.launch({ headless: true })
try {
  const outputs = {}
  outputs.baseline = await renderBoard(browser, {
    output: 'V5_CULTIVATION_REOPEN_BASELINE_VS_NEW.png',
    title: 'Cultivation 1440 · Accepted Visual Grammar vs Reopened Contract',
    subtitle: 'same V5 workbench grammar · real field/sample/batch composition',
    items: [
      { label: '基线 · 已接受 V5 视觉方向', absolutePath: acceptedBaseline },
      { label: '新合同 · 单田块 Ready', file: states[0].file },
    ],
    width: 1840,
    columns: 2,
    frameHeight: 650,
  })
  outputs.thirty = await renderThirtyPercent(browser)
  outputs.blur = await renderBoard(browser, {
    output: 'V5_CULTIVATION_REOPEN_BLUR.png',
    title: 'Cultivation Contract Reopen · Blur Hierarchy Check',
    subtitle: 'four required 1440 states · hierarchy and density only',
    items: states,
    width: 1840,
    columns: 2,
    frameHeight: 525,
    blur: true,
  })
  const checksums = Object.fromEntries(Object.entries(outputs).map(([key, value]) => [key, createHash('sha256').update(value).digest('hex')]))
  await writeFile(path.join(runtimeRoot, 'CULTIVATION_REOPEN_BOARD_SHA256.json'), `${JSON.stringify({ gate: 'PASS', checksums }, null, 2)}\n`, 'utf8')
  console.log('V5_CULTIVATION_REOPEN_BOARDS=PASS')
} finally {
  await browser.close()
}
