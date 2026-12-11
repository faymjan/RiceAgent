import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(`../${path}`, import.meta.url), 'utf8')

test('Satellite contract keeps Farm and Season required, Field optional, AOI required, and dose control real', async () => {
  const source = await read('src/presentation/config/expertToolConfigs.ts')
  assert.match(source, /satellite:[\s\S]*algorithmKey: 'satellite_fertilization'/)
  assert.match(source, /satellite:[\s\S]*requiresFarm: true[\s\S]*requiresField: false[\s\S]*requiresSeason: true[\s\S]*requiresAoi: true[\s\S]*supportsDoseControl: true/)
})

test('Satellite owns a bounded three-stage workbench derived from its real task shape', async () => {
  const source = await read('src/presentation/components/expert/SatelliteProfessionalWorkbench.vue')
  assert.match(source, /data-tool-specialization="satellite"/)
  assert.match(source, /01'[\s\S]*生产范围[\s\S]*02'[\s\S]*空间输入[\s\S]*03'[\s\S]*处方控制与执行/)
  assert.equal((source.match(/current: activeStage\.value ===/g) || []).length, 3)
  assert.match(source, /!contextReady\.value \? 1 : !props\.hasAoi \? 2 : 3/)
})

test('Satellite presentation exposes the AOI boundary without fabricating a scene, map, or artifact', async () => {
  const source = await read('src/presentation/components/expert/SatelliteProfessionalWorkbench.vue')
  assert.match(source, /场景元数据[\s\S]*本页未提供/)
  assert.match(source, /确认范围不等于场景质量或执行资格/)
  assert.doesNotMatch(source, /selectedAsset|capture_date|sensor_type|cloud_percent|stac|<canvas|GisMap|download/i)
})

test('Satellite preserves authoritative AUTO USER_RANGE payload semantics', async () => {
  const [component, adapter] = await Promise.all([read('src/presentation/components/expert/SatelliteProfessionalWorkbench.vue'), read('src/adapters/expert.ts')])
  assert.match(component, /StandardParameters dose-control/)
  assert.match(adapter, /min_rate_kg_per_mu:[\s\S]*mode === 'USER_RANGE'/)
  assert.match(adapter, /max_rate_kg_per_mu:[\s\S]*mode === 'USER_RANGE'/)
})

test('Satellite page uses the shared V5 shell and task-state-only route policy', async () => {
  const [page, routes] = await Promise.all([read('src/presentation/pages/expert/ProfessionalToolPage.vue'), read('src/router/routes.ts')])
  assert.match(page, /SatelliteProfessionalWorkbench v-else-if="isSatellite"/)
  assert.match(page, /SatelliteIcon v-else-if="isSatellite"/)
  assert.match(routes, /path: '\/expert\/satellite'[\s\S]*contextPanel: 'task-state-only'/)
})

test('Satellite harness allows only real Ready and service-blocked evidence', async () => {
  const source = await read('tests/fixtures/p5-visual-harness.ts')
  assert.match(source, /requestedTool === 'satellite_fertilization'[\s\S]*TEST_ONLY_SATELLITE_STATE_FIXTURE_UNAVAILABLE/)
  assert.doesNotMatch(source, /alg_task_satellite|alg_result_satellite/i)
})

test('Satellite finalization covers the required responsive and real-state evidence', async () => {
  const [capture, boards] = await Promise.all([read('tests/v5-satellite-finalization-capture.mjs'), read('tests/v5-satellite-finalization-boards.mjs')])
  for (const viewport of ['1920, 1080', '1440, 900', '1024, 768', '768, 1024', '390, 844']) assert.match(capture, new RegExp(viewport))
  for (const state of ['READY_AUTO', 'USER_RANGE', 'USER_RANGE_INVALID', 'AOI_UNCONFIRMED', 'BLOCKED_SERVICE', 'MISSING_SCOPE', 'OPTIONAL_FIELD_SELECTED']) assert.match(capture, new RegExp(state))
  for (const file of ['V5_SATELLITE_FINAL_RESPONSIVE_MATRIX', 'V5_SATELLITE_FINAL_STATE_MATRIX', 'V5_SATELLITE_FINAL_30_PERCENT_MATRIX', 'V5_SATELLITE_FINAL_BLUR_MATRIX', 'V5_SATELLITE_FINAL_1440_BEFORE_AFTER', 'V5_SATELLITE_FINAL_FAMILY_REGRESSION_MATRIX']) assert.match(boards, new RegExp(file))
  assert.match(capture, /runningVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED'/)
  assert.match(capture, /resultVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED'/)
  assert.match(capture, /gisVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED'/)
  assert.match(capture, /downloadVisualFixture: 'BLOCKED_REAL_FIXTURE_REQUIRED'/)
})

test('Satellite responsive rules keep context, spatial facts, AOI, and controls touch-safe without a new palette', async () => {
  const source = await read('src/presentation/components/expert/SatelliteProfessionalWorkbench.vue')
  assert.match(source, /@media \(max-width: 768px\)[\s\S]*context-selector__grid[\s\S]*repeat\(2, minmax\(0, 1fr\)\)[\s\S]*v2-touch-target-min/)
  assert.match(source, /@media \(max-width: 520px\)[\s\S]*satellite-source__facts[\s\S]*grid-template-columns: minmax\(0, 1fr\)/)
  assert.doesNotMatch(source, /#[0-9a-f]{3,8}|rgba?\(/i)
})
