import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(path, 'utf8')
const fixture = await read('tests/fixtures/final-ui-visual-fixture-backend.mjs')
const harness = await read('tests/fixtures/final-ui-visual-fixture-harness.ts')
const map = await read('src/presentation/components/spatial/GisMap.vue')
const canvas = await read('src/presentation/components/spatial/GisCanvas.vue')
const summary = await read('src/presentation/components/spatial/SpatialResultSummary.vue')
const context = await read('src/presentation/components/analysis/AnalysisContextPanel.vue')

async function productionSource() {
  const files = []
  async function walk(dir) {
    for (const entry of await readdir(dir, { withFileTypes: true })) {
      const path = `${dir}/${entry.name}`
      if (entry.isDirectory()) await walk(path)
      else files.push(await read(path))
    }
  }
  await walk('src')
  return files.join('\n')
}

test('1 authenticated fixture is explicit test-only and isolated from production', async () => {
  assert.match(fixture, /TEST ONLY/)
  assert.match(harness, /TEST ONLY/)
  assert.match(fixture, /visual_fixture_user/)
  assert.match(fixture, /visual_fixture_org/)
  assert.match(harness, /visual_fixture_user:visual_fixture_org/)
  assert.equal((await productionSource()).includes('p6_5-visual'), false)
})

test('2 fixture contains no credential or production auth bypass', () => {
  assert.doesNotMatch(`${fixture}\n${harness}`, /Bearer\s+[A-Za-z0-9._-]+|sk-[A-Za-z0-9_-]+|hardcoded.*token|auth.*bypass/i)
  assert.doesNotMatch(harness, /password|document\.cookie/)
  assert.match(fixture, /\/api\/auth\/context/)
})

test('3 visual data covers realistic density and honest degraded states', () => {
  for (const value of ['高标准农田水稻新品种示范区', 'BAND_MAPPING_UNRESOLVED', 'SERVICE_UNAVAILABLE', 'running', 'failed', 'evidence', 'rgbFiles']) assert.match(fixture, new RegExp(value, 'i'))
  assert.match(fixture, /rgb_prescription_display\.cog\.tif/)
  assert.match(fixture, /Range/)
})

test('4 GIS is map-first without a giant workspace card', () => {
  assert.match(map, /clamp\(520px, 66vh, 680px\)/)
  assert.match(canvas, /<GisMap/)
  assert.doesNotMatch(`${map}\n${canvas}`, /AppCard|class="[^"]*card/)
  assert.ok(canvas.indexOf('<GisMap') < canvas.indexOf('查看处方详情'))
})

test('5 GIS metrics and titles use one restrained hierarchy', async () => {
  assert.match(summary, /平均施用量/)
  assert.match(summary, /执行范围/)
  assert.doesNotMatch(summary, /<h[12]/)
  for (const file of ['src/presentation/components/results/CultivationResultRenderer.vue', 'src/presentation/components/results/PhenologyResultRenderer.vue']) {
    const source = await read(file)
    assert.doesNotMatch(source, /<h2>\{\{\s*result\.title\s*\}\}<\/h2>/)
  }
})

test('6 presentation palette stays separate from scientific values', async () => {
  const tokens = await read('src/design/tokens.css')
  for (const name of ['--v2-color-map-low', '--v2-color-map-mid', '--v2-color-map-high']) assert.match(tokens, new RegExp(name))
  assert.match(map, /entry\.value/)
  assert.doesNotMatch(map, /entry\.displayColor/)
  assert.doesNotMatch(map, /#[0-9a-f]{3,8}/i)
})

test('7 context panel provides prescription and legend continuity', () => {
  assert.match(context, /处方/)
  assert.match(context, /图例与空间数据/)
  assert.match(context, /projection\.value\.spatial && ids\.includes\('data'\) \? 'data'/)
})

test('8 responsive composition covers required visual widths', async () => {
  const sources = `${map}\n${canvas}\n${summary}\n${await read('src/styles/global.css')}`
  for (const width of ['767px', '1023px', '1279px']) assert.match(sources, new RegExp(width))
  assert.match(summary, /spatial-result-summary > p:first-child \{ display: none/)
  assert.match(canvas, /gis-canvas__compact-details/)
})

test('9 loaded map status disappears and failures retain a clear overlay', () => {
  assert.match(map, /v-if="phase !== 'ready'"/)
  assert.match(map, /phase\.value === 'error'/)
  assert.match(map, /role="status"/)
})
