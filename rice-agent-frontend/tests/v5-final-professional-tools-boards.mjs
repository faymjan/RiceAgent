/** TEST ONLY: consolidated five-tool release-review matrices from fresh browser captures. */
import { createHash } from 'node:crypto'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const runtimeRoot = process.env.V5_FINAL_REVALIDATION_ROOT
  ? path.resolve(process.env.V5_FINAL_REVALIDATION_ROOT)
  : path.resolve('..', 'V5_FINAL_PRODUCT_REVALIDATION_runtime')
const outputRoot = path.join(runtimeRoot, 'visual')
const evidenceRoot = path.join(runtimeRoot, 'runtime')
await Promise.all([mkdir(outputRoot, { recursive: true }), mkdir(evidenceRoot, { recursive: true })])

const familyPaths = {
  RGB: path.join(runtimeRoot, 'families', 'RGB', 'visual', 'screenshots'),
  M3M: path.join(runtimeRoot, 'families', 'RGB_M3M', 'visual', 'screenshots'),
  CULTIVATION: path.join(runtimeRoot, 'families', 'CULTIVATION', 'visual'),
  PHENOLOGY: path.join(runtimeRoot, 'families', 'PHENOLOGY', 'visual', 'screenshots'),
  SATELLITE: path.join(runtimeRoot, 'families', 'SATELLITE', 'visual', 'screenshots'),
}

const toolLabels = {
  RGB: '无人机 RGB 追肥处方',
  M3M: '无人机多光谱追肥处方',
  CULTIVATION: '栽培方案',
  PHENOLOGY: '生育期预测',
  SATELLITE: '卫星追肥处方',
}

const fileFor = (tool, width) => ({
  RGB: `V5_D_RGB_READY_AUTO_${width}.png`,
  M3M: `V5_M3M_FINAL_AUTO_${width}.png`,
  CULTIVATION: `CULTIVATION_REOPEN_FINAL_SINGLE_READY_${width}.png`,
  PHENOLOGY: width === 390 ? 'V5_PHENOLOGY_FINAL_READY_390_TOP.png' : `V5_PHENOLOGY_FINAL_READY_${width}.png`,
  SATELLITE: width === 390 ? 'V5_SATELLITE_FINAL_READY_AUTO_390_TOP.png' : `V5_SATELLITE_FINAL_READY_AUTO_${width}.png`,
}[tool])

const item = (tool, file, state, viewport) => ({
  tool,
  label: `${toolLabels[tool]} · ${viewport}px · ${state}`,
  file,
  source: path.join(familyPaths[tool], file),
})

const tools = ['RGB', 'M3M', 'CULTIVATION', 'PHENOLOGY', 'SATELLITE']
const widths = [1920, 1440, 1024, 768, 390]
const responsive = tools.flatMap(tool => widths.map(width => item(tool, fileFor(tool, width), tool === 'M3M' ? '严格核验' : '可执行', width)))
const ready1440 = tools.map(tool => item(tool, fileFor(tool, 1440), tool === 'M3M' ? '严格核验' : '可执行', 1440))
const ready390 = tools.map(tool => item(tool, fileFor(tool, 390), tool === 'M3M' ? '严格核验' : '可执行', 390))
const states = [
  item('RGB', 'V5_D_RGB_READY_AUTO_1440.png', '可执行', 1440),
  item('RGB', 'V5_D_RGB_USER_RANGE_INVALID_1440.png', '输入待调整', 1440),
  item('M3M', 'V5_M3M_FINAL_AUTO_1440.png', '波段待确认', 1440),
  item('M3M', 'V5_M3M_FINAL_SERVICE_UNAVAILABLE_1440.png', '服务暂不可用', 1440),
  item('CULTIVATION', 'CULTIVATION_REOPEN_FINAL_MULTI_READY_1440.png', '多田块可计算', 1440),
  item('CULTIVATION', 'CULTIVATION_REOPEN_FINAL_SCALE_BLOCKED_12_1440.png', '12 田块待补齐', 1440),
  item('PHENOLOGY', 'V5_PHENOLOGY_FINAL_READY_1440.png', '可预测', 1440),
  item('PHENOLOGY', 'V5_PHENOLOGY_FINAL_BLOCKED_SERVICE_1440.png', '服务暂不可用', 1440),
  item('SATELLITE', 'V5_SATELLITE_FINAL_READY_AUTO_1440.png', '可执行', 1440),
  item('SATELLITE', 'V5_SATELLITE_FINAL_AOI_UNCONFIRMED_1440.png', '空间范围待确认', 1440),
]

const sha256 = buffer => createHash('sha256').update(buffer).digest('hex')

async function hydrate(items) {
  return Promise.all(items.map(async entry => {
    const bytes = await readFile(entry.source)
    return { ...entry, bytes, src: `data:image/png;base64,${bytes.toString('base64')}`, sourceSha256: sha256(bytes) }
  }))
}

function escapeHtml(value) {
  return String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
}

async function render(browser, { file, title, subtitle, items, columns, width, frameHeight, thumbnail = false, blur = false }) {
  const sources = await hydrate(items)
  const rows = Math.ceil(sources.length / columns)
  const height = 104 + rows * (frameHeight + 54) + Math.max(0, rows - 1) * 14 + 24
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  try {
    const cells = sources.map(entry => `<article><div class="label"><strong>${escapeHtml(entry.label)}</strong><small>${escapeHtml(entry.tool)}</small></div><div class="frame"><img src="${entry.src}" alt="${escapeHtml(entry.label)}"></div></article>`).join('')
    await page.setContent(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
      *{box-sizing:border-box}html,body{margin:0}body{background:#e8eff0;color:#12343a;font-family:Inter,"Microsoft YaHei",system-ui,sans-serif;padding:22px}
      header{align-items:baseline;display:flex;gap:20px;justify-content:space-between;margin-bottom:16px}h1{font-size:21px;letter-spacing:.01em;margin:0}header span{color:#657b80;font-size:12px;text-align:right}
      main{display:grid;gap:14px;grid-template-columns:repeat(${columns},minmax(0,1fr))}article{background:#fff;border:1px solid #cbdadd;border-radius:10px;box-shadow:0 2px 8px rgba(18,52,58,.05);overflow:hidden}
      .label{align-items:center;border-bottom:1px solid #dbe5e7;display:flex;gap:8px;height:42px;justify-content:space-between;padding:0 11px}.label strong{font-size:11px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.label small{color:#72878b;font-size:9px;white-space:nowrap}
      .frame{align-items:center;background:#f5f8f8;display:flex;height:${frameHeight}px;justify-content:center;overflow:hidden;padding:${thumbnail ? 18 : 0}px}.frame img{display:block;filter:${blur ? 'blur(7px)' : 'none'};height:${thumbnail ? '30%' : '100%'};max-width:100%;object-fit:contain;transform:${blur ? 'scale(1.025)' : 'none'};width:${thumbnail ? '30%' : '100%'}}
    </style></head><body><header><h1>${escapeHtml(title)}</h1><span>${escapeHtml(subtitle)}</span></header><main>${cells}</main></body></html>`)
    await page.waitForFunction(() => [...document.images].every(image => image.complete && image.naturalWidth > 0))
    const destination = path.join(outputRoot, file)
    const bytes = await page.screenshot({ path: destination, fullPage: true, animations: 'disabled' })
    return { file, sha256: sha256(bytes), sources: sources.map(({ label, source, sourceSha256 }) => ({ label, source, sourceSha256 })) }
  } finally {
    await page.close()
  }
}

const browser = await chromium.launch({ headless: true })
const manifest = []
try {
  const subtitle = '真实产品组件 · truth-safe fixture · 五工具统一复验'
  manifest.push(await render(browser, { file: 'V5_FINAL_PROFESSIONAL_TOOLS_1440_MATRIX.png', title: 'V5 专业工具 · 1440 总矩阵', subtitle, items: ready1440, columns: 3, width: 1800, frameHeight: 390 }))
  manifest.push(await render(browser, { file: 'V5_FINAL_PROFESSIONAL_TOOLS_390_MATRIX.png', title: 'V5 专业工具 · 390 总矩阵', subtitle, items: ready390, columns: 5, width: 1800, frameHeight: 520 }))
  manifest.push(await render(browser, { file: 'V5_FINAL_PROFESSIONAL_TOOLS_RESPONSIVE_MATRIX.png', title: 'V5 专业工具 · 响应式总矩阵', subtitle: '每行一个工具 · 1920 / 1440 / 1024 / 768 / 390', items: responsive, columns: 5, width: 2200, frameHeight: 310 }))
  manifest.push(await render(browser, { file: 'V5_FINAL_PROFESSIONAL_TOOLS_STATE_MATRIX.png', title: 'V5 专业工具 · 状态总矩阵', subtitle: '可执行、待补齐、输入无效、服务不可用与严格核验', items: states, columns: 5, width: 2200, frameHeight: 330 }))
  manifest.push(await render(browser, { file: 'V5_FINAL_PROFESSIONAL_TOOLS_30_PERCENT_MATRIX.png', title: 'V5 专业工具 · 30% 结构核验', subtitle, items: ready1440, columns: 5, width: 2000, frameHeight: 310, thumbnail: true }))
  manifest.push(await render(browser, { file: 'V5_FINAL_PROFESSIONAL_TOOLS_BLUR_MATRIX.png', title: 'V5 专业工具 · 模糊结构核验', subtitle, items: states, columns: 5, width: 2200, frameHeight: 330, blur: true }))
} finally {
  await browser.close()
}

await writeFile(path.join(evidenceRoot, 'V5_FINAL_PROFESSIONAL_TOOLS_MATRIX_MANIFEST.json'), `${JSON.stringify({ status: 'PASS', generatedAt: new Date().toISOString(), matrices: manifest }, null, 2)}\n`, 'utf8')
console.log(`V5_FINAL_PROFESSIONAL_TOOLS_BOARDS=PASS matrices=${manifest.length}`)
