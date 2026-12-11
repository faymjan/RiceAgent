import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = file => readFile(new URL(file, import.meta.url), 'utf8')
const [config, page, cultivation, routes, harness, backend, capture, boards] = await Promise.all([
  read('../src/presentation/config/expertToolConfigs.ts'),
  read('../src/presentation/pages/expert/ProfessionalToolPage.vue'),
  read('../src/presentation/components/expert/CultivationProfessionalWorkbench.vue'),
  read('../src/router/routes.ts'),
  read('./fixtures/p5-visual-harness.ts'),
  read('./fixtures/final-ui-visual-fixture-backend.mjs'),
  read('./product-workspace-browser.mjs'),
  read('../src/presentation/components/expert/product-workspace.css'),
])

test('Cultivation keeps its real planning contract and exposes no copied prescription controls', () => {
  const declaration = config.match(/cultivation:\s*\{[^\n]+/)?.[0] || ''
  assert.match(declaration, /archetype: 'planning'/)
  assert.match(declaration, /requiresFarm: true/)
  assert.match(declaration, /requiresField: true/)
  assert.match(declaration, /requiresSeason: true/)
  assert.match(declaration, /requiresAoi: false/)
  assert.match(declaration, /supportsDoseControl: false/)
  assert.doesNotMatch(declaration, /assetModality/)
  assert.doesNotMatch(cultivation, /InputAssetSelector|StandardParameters|AUTO|USER_RANGE|map-canvas/)
})

test('Cultivation uses a bounded composition and a distinct five-stage field-sampling task model', () => {
  assert.match(page, /CultivationProfessionalWorkbench/)
  for (const marker of ['cultivation-stage-scope', 'cultivation-stage-sampling', 'cultivation-stage-inputs', 'cultivation-stage-preflight', 'cultivation-stage-execution']) assert.match(cultivation, new RegExp(marker))
  assert.match(cultivation, /:aria-current="stage === index \+ 1/)
  assert.match(cultivation, /SINGLE_FIELD/)
  assert.match(cultivation, /MULTI_FIELD/)
  assert.match(cultivation, /个田块/)
  assert.match(cultivation, /数据通过/)
  assert.match(cultivation, /待修正/)
  assert.match(cultivation, /filteredFields/)
  assert.match(cultivation, /currentField/)
  assert.doesNotMatch(page, /UniversalProfessionalToolPage/)
})

test('Cultivation source facts bind exact soil values and execution remains server-state-driven', () => {
  for (const field of ['ph', 'organic_matter_g_kg', 'total_n_g_kg', 'alkali_hydrolyzable_n_mg_kg', 'available_p_mg_kg', 'available_k_mg_kg']) assert.match(cultivation, new RegExp(field))
  for (const field of ['target_yield_kg_per_mu', 'seed_purity_percent', 'germination_rate_percent', 'emergence_rate_percent', 'thousand_grain_weight_g']) assert.match(cultivation, new RegExp(field))
  assert.match(cultivation, /:disabled="!canCheck \|\| checking"/)
  assert.match(cultivation, /:disabled="!canSubmit \|\| submitting"/)
  assert.match(cultivation, /child\.registry_task_id/)
  assert.match(cultivation, /v-if="child.result_id"/)
  assert.match(cultivation, /:disabled="!canSubmit \|\| submitting"/)
  assert.match(cultivation, /任一阻断都不会创建子任务/)
  assert.doesNotMatch(cultivation, /fake|mock|confidence/i)
})

test('Cultivation adopts the task-state-only shell policy and existing truth-safe fixtures', () => {
  assert.match(routes, /expertCultivation[^\n]+contextPanel: 'task-state-only'/)
  assert.match(harness, /requestedRoute === '\/expert\/cultivation'/)
  assert.match(harness, /fixtureState === 'existing-task'/)
  assert.match(harness, /fixtureState === 'existing-result'/)
  assert.match(harness, /fixtureState === 'degraded'/)
  assert.match(backend, /alg_task_cultivation001/)
  assert.match(backend, /alg_result_cultivation001/)
  assert.match(backend, /\$\{id\}_pdf001/)
})

test('Cultivation reuses semantic V5 roles without tool-specific color tokens', () => {
  assert.doesNotMatch(cultivation, /#[0-9a-f]{3,8}|rgba\(/i)
  assert.doesNotMatch(cultivation, /--(?:v2|app)-cultivation-/)
  assert.match(cultivation, /product-workspace.css/)
  assert.match(boards, /@media\(max-width:1199px\)/)
  assert.match(boards, /@media\(max-width:767px\)/)
  assert.match(boards, /pw-source-toggle/)
})

test('Cultivation finalization covers required responsive and real-state evidence', () => {
  assert.match(capture, /1920,1440,1024,768,390/)
  for (const kind of ['cultivation-scope','cultivation-missing-binding','cultivation-inputs','cultivation-preflight-blocked','cultivation-partial-fixture','rgb-ready','m3m-blocked','cancel-requested','cancel-confirmed']) assert.match(capture, new RegExp(kind))
  assert.match(capture, /draft restored/)
  assert.match(capture, /focused input above bottom navigation/)
})
