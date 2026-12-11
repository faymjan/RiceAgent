import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(`../${path}`, import.meta.url), 'utf8')

test('Phenology owns a bounded V5 workbench with a factual three-stage model', async () => {
  const source = await read('src/presentation/components/expert/PhenologyProfessionalWorkbench.vue')
  assert.match(source, /data-tool-archetype="prediction"/)
  assert.match(source, /01'[\s\S]*生产范围[\s\S]*02'[\s\S]*预测依据[\s\S]*03'[\s\S]*执行与交接/)
  assert.equal((source.match(/current: activeStage\.value ===/g) || []).length, 3)
})
test('Phenology basis uses only registered season fields and preserves the provider boundary', async () => {
  const source = await read('src/presentation/components/expert/PhenologyProfessionalWorkbench.vue')
  for (const field of ['crop', 'variety_name', 'sowing_date', 'transplanting_date']) assert.match(source, new RegExp(`selectedSeason\\?\\.${field}`))
  assert.match(source, /待确认\/非生产参数/)
  assert.match(source, /生产预测仍被阻断/)
  assert.doesNotMatch(source, /confidence|probability|预测日期：|预计成熟|预计抽穗|<canvas|<svg|chart/i)
})

test('Phenology page uses shared professional grammar without a persistent context rail', async () => {
  const [page, routes] = await Promise.all([read('src/presentation/pages/expert/ProfessionalToolPage.vue'), read('src/router/routes.ts')])
  assert.match(page, /PhenologyProfessionalWorkbench v-else-if="isPhenology"/)
  assert.match(page, /CalendarRange v-else-if="isPhenology"/)
  assert.match(routes, /path: '\/expert\/phenology'[\s\S]*contextPanel: 'task-state-only'/)
})

test('Phenology execution uses governed submission and existing-result reads', async () => {
  const [source, panel] = await Promise.all([read('src/presentation/components/expert/PhenologyProfessionalWorkbench.vue'), read('src/presentation/components/expert/PhenologyGovernedWorkflow.vue')])
  assert.match(source, /PhenologyGovernedWorkflow/)
  for (const required of ['qualifySubmission', 'submitAlgorithm', 'readExact', 'FRESH_REQUIRED', 'sessionStorage', 'parameter_source_ref']) assert.ok(panel.includes(required))
  assert.match(panel, /mode:'phenology_async'/)
  assert.match(panel, /parameters:\{\}/)
  assert.doesNotMatch(panel, /<input|confidence|observed|<canvas/)
})

test('Phenology visual fixture is route-matched and does not fabricate a running task', async () => {
  const source = await read('tests/fixtures/p5-visual-harness.ts')
  assert.match(source, /requestedTool === 'phenology'[\s\S]*alg_task_phenology001[\s\S]*alg_result_phenology001/)
  assert.doesNotMatch(source, /alg_task_phenology_running|phenology.*existing-task/i)
})

test('Phenology mobile basis and scope controls follow the accepted touch-safe reflow', async () => {
  const source = await read('src/presentation/components/expert/PhenologyProfessionalWorkbench.vue')
  assert.match(source, /@media \(max-width: 768px\)[\s\S]*app-select-wrap[\s\S]*--v2-touch-target-min/)
  assert.match(source, /@media \(max-width: 768px\)[\s\S]*phenology-basis__facts[\s\S]*repeat\(2, minmax\(0, 1fr\)\)/)
  assert.match(source, /@media \(max-width: 520px\)[\s\S]*phenology-basis__facts[\s\S]*minmax\(0, 1fr\)/)
})

test('Phenology finalization evidence covers required responsive and truth-safe states', async () => {
  const [capture, boards] = await Promise.all([read('tests/v5-phenology-finalization-capture.mjs'), read('tests/v5-phenology-finalization-boards.mjs')])
  for (const width of [1920, 1440, 1024, 768, 390]) assert.match(capture, new RegExp(`V5_PHENOLOGY_FINAL_READY_\\$\\{width\\}\\.png|V5_PHENOLOGY_FINAL_READY_${width}\\.png`))
  for (const state of ['BLOCKED_SERVICE', 'RESULT', 'MISSING_SCOPE']) assert.match(capture, new RegExp(state))
  assert.match(capture, /runningVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED'/)
  for (const board of ['RESPONSIVE_MATRIX', 'STATE_MATRIX', '30_PERCENT_MATRIX', 'BLUR_MATRIX', '1440_BEFORE_AFTER', 'RGB_M3M_CULTIVATION_REGRESSION_MATRIX']) assert.match(boards, new RegExp(board))
})
