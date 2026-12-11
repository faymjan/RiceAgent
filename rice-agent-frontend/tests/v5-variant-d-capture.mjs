/** TEST ONLY: deterministic 1440 capture of the real Variant D RGB production component. */
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const origin = process.env.V5_D_ORIGIN || 'http://127.0.0.1:58272'
const outputRoot = path.resolve('..', 'V5_VARIANT_D_runtime', 'visual')
await mkdir(outputRoot, { recursive: true })

const browser = await chromium.launch({ headless: true })
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, locale: 'zh-CN', colorScheme: 'light', reducedMotion: 'reduce' })
const page = await context.newPage()
const consoleErrors = []
const pageErrors = []
page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
page.on('pageerror', error => pageErrors.push(error.message))

try {
  const url = `${origin}/?route=${encodeURIComponent('/expert/rgb')}`
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 })
  await page.locator('.professional-workbench[data-visual-ready], .professional-workbench').first().waitFor({ state: 'visible', timeout: 30000 })
  const scope = page.locator('.context-selector select')
  await scope.nth(0).selectOption('farm_visual_001')
  await scope.nth(1).selectOption('field_visual_001')
  await scope.nth(2).selectOption('season_visual_001')
  await page.locator('.asset-selector select').selectOption('asset_visual_rgb001')
  await page.getByRole('button', { name: '检查分析条件' }).click()
  await page.getByText('已就绪，可执行', { exact: true }).waitFor({ state: 'visible', timeout: 15000 })
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.waitForFunction(() => document.fonts.status === 'loaded')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))

  const evidence = await page.evaluate(() => {
    const rect = selector => document.querySelector(selector)?.getBoundingClientRect().toJSON() || null
    const sections = [...document.querySelectorAll('.professional-workbench-section')]
    const darkAreas = [...document.querySelectorAll('.professional-tool--workbench *')].filter(element => {
      const box = element.getBoundingClientRect()
      if (box.width * box.height < innerWidth * innerHeight * .05) return false
      const background = getComputedStyle(element).backgroundColor
      const values = background.match(/[\d.]+/g)?.map(Number)
      const color = values?.slice(0, 3)
      const alpha = background.startsWith('rgba') ? values?.[3] ?? 0 : 1
      if (!color || alpha < .6) return false
      const rgb = Math.max(...color) <= 1 ? color.map(value => value * 255) : color
      return (rgb[0] + rgb[1] + rgb[2]) / 3 < 75
    })
    return {
      viewport: { width: innerWidth, height: innerHeight },
      route: document.body.dataset.visualRoute,
      state: document.body.dataset.visualState,
      toolKey: document.querySelector('.professional-tool')?.getAttribute('data-tool-key'),
      horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      globalSidebarCount: document.querySelectorAll('.global-sidebar').length,
      secondSidebarCount: document.querySelectorAll('.professional-tool--workbench aside, .professional-tool--workbench [class*="local-rail"]').length,
      breadcrumb: rect('.professional-breadcrumb'),
      applicationHeader: rect('.professional-application-header'),
      stageAwareness: rect('.professional-stage-awareness'),
      stageCount: document.querySelectorAll('.professional-stage-awareness li').length,
      currentStageCount: document.querySelectorAll('.professional-stage-awareness [aria-current="step"]').length,
      visibleSectionCount: sections.filter(element => getComputedStyle(element).display !== 'none').length,
      workbench: rect('.professional-workbench'),
      executionBar: rect('.submit-area--execution-bar'),
      permanentRightRailPresent: Boolean(document.querySelector('.professional-tool-workspace > aside')),
      sidecarPolicy: document.querySelector('.professional-tool-workspace')?.getAttribute('data-context-policy'),
      readyStatus: document.querySelector('.submit-area--ready h2')?.textContent?.trim(),
      actionLabels: [...document.querySelectorAll('.submit-area--execution-bar button')].map(element => element.textContent?.trim()),
      selectedMode: document.querySelector('.standard-parameters__mode [aria-checked="true"] strong')?.textContent?.trim(),
      selectedAsset: document.querySelector('.asset-selector select')?.value,
      cardAsLayoutCrutchCount: sections.filter(element => {
        const style = getComputedStyle(element)
        return style.boxShadow !== 'none' || parseFloat(style.borderRadius) > 0 || (style.borderLeftWidth !== '0px' && style.borderRightWidth !== '0px')
      }).length,
      largeDarkAreaCount: darkAreas.length,
      marketingHeroPresent: Boolean(document.querySelector('.marketing-hero, .tool-header')),
      fullyAboveFold: (document.querySelector('.submit-area--execution-bar')?.getBoundingClientRect().bottom || Infinity) <= innerHeight,
    }
  })

  if (evidence.viewport.width !== 1440 || evidence.viewport.height !== 900 || evidence.state !== 'ready' || evidence.toolKey !== 'rgb' || evidence.horizontalOverflow || evidence.globalSidebarCount !== 1 || evidence.secondSidebarCount || evidence.stageCount !== 3 || evidence.currentStageCount !== 1 || evidence.visibleSectionCount !== 3 || evidence.permanentRightRailPresent || evidence.cardAsLayoutCrutchCount || evidence.largeDarkAreaCount || evidence.marketingHeroPresent || !evidence.fullyAboveFold || consoleErrors.length || pageErrors.length) {
    throw new Error(`Variant D capture sanity failed: ${JSON.stringify({ evidence, consoleErrors, pageErrors })}`)
  }

  const file = 'V5_VARIANT_D_RGB_1440_READY.png'
  const pixels = await page.screenshot({ path: path.join(outputRoot, file), animations: 'disabled' })
  const manifest = { file, url, source: 'real production RGB component', viewport: { width: 1440, height: 900 }, evidence, consoleErrors, pageErrors, sha256: createHash('sha256').update(pixels).digest('hex') }
  await writeFile(path.join(outputRoot, 'V5_VARIANT_D_SCREENSHOT_MANIFEST.json'), `${JSON.stringify(manifest, null, 2)}\n`, 'utf8')
  console.log('V5_VARIANT_D_CAPTURE=PASS')
} finally {
  await context.close()
  await browser.close()
}
