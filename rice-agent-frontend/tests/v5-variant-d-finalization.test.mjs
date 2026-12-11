import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = file => readFile(new URL(file, import.meta.url), 'utf8')
const [page, parameters, asset, submit, shell, routes, routeTypes, stageAwareness, capture, boards] = await Promise.all([
  read('../src/presentation/pages/expert/ProfessionalToolPage.vue'),
  read('../src/presentation/components/expert/StandardParameters.vue'),
  read('../src/presentation/components/expert/InputAssetSelector.vue'),
  read('../src/presentation/components/expert/SubmitArea.vue'),
  read('../src/presentation/layouts/AppShell.vue'),
  read('../src/router/routes.ts'),
  read('../src/router/types.ts'),
  read('../src/presentation/components/expert/ProfessionalStageAwareness.vue'),
  read('./v5-variant-d-finalization-capture.mjs'),
  read('./v5-variant-d-finalization-boards.mjs'),
])

test('responsive finalization is scoped to the accepted RGB professional workbench branch', () => {
  assert.match(page, /key === 'rgb'/)
  assert.match(page, /@media \(min-width: 1600px\)/)
  assert.match(page, /@media \(max-width: 768px\)/)
  assert.match(parameters, /@media \(max-width: 600px\)/)
  assert.match(asset, /@media \(max-width: 520px\)/)
  assert.match(submit, /@media \(max-width: 768px\)/)
  assert.match(routeTypes, /contextPanel\?: 'persistent' \| 'drawer' \| 'task-state-only'/)
  assert.match(routes, /name: ROUTE_NAMES\.expertRgb[\s\S]*contextPanel: 'task-state-only'/)
  assert.match(shell, /route\.meta\.contextPanel === 'persistent'/)
  assert.doesNotMatch(shell, /ROUTE_NAMES\.expertRgb/)
})

test('stage current and complete semantics are mutually exclusive and reduced-motion aware', () => {
  assert.match(page, /complete: activeStage\.value > 1/)
  assert.match(page, /complete: activeStage\.value > 2/)
  assert.match(page, /complete: false, current: activeStage\.value === 3/)
  assert.match(page, /prefers-reduced-motion: reduce/)
  assert.match(page, /reducedMotion \? 'auto' : 'smooth'/)
  assert.match(stageAwareness, /aria-current/)
})

test('USER_RANGE preserves domain names, radio semantics, labels, units and real validation', () => {
  assert.match(parameters, /role="radiogroup"/)
  assert.match(parameters, /role="radio"/)
  assert.match(parameters, /aria-checked/)
  assert.match(parameters, /name="min_rate_kg_per_mu"/)
  assert.match(parameters, /name="max_rate_kg_per_mu"/)
  assert.match(parameters, /kg\/亩/)
  assert.match(parameters, /dose-range-validation/)
})

test('capture matrix covers every required viewport and state with product audits', () => {
  for (const width of [1920, 1440, 1024, 768, 390]) assert.match(capture, new RegExp(`V5_D_RGB_READY_AUTO_${width}\\.png`))
  for (const file of ['V5_D_RGB_USER_RANGE_1440.png', 'V5_D_RGB_USER_RANGE_390.png', 'V5_D_RGB_USER_RANGE_INVALID_1440.png', 'V5_D_RGB_USER_RANGE_INVALID_390.png']) assert.match(capture, new RegExp(file.replace('.', '\\.')))
  for (const audit of ['horizontalOverflow', 'bottomNavOcclusion', 'touchTargetsPass', 'defaultFocusTag', 'focusVisible', 'reducedMotionBehavior']) assert.match(capture, new RegExp(audit))
})

test('running and result evidence fail closed when real state is unavailable', () => {
  assert.match(capture, /runningSidecarVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED'/)
  assert.match(capture, /resultHandoffVisualFixture: 'BLOCKED_REAL_STATE_REQUIRED'/)
})

test('review output stays concise and includes exactly the requested matrix types', () => {
  for (const file of ['V5_D_RESPONSIVE_MATRIX.png', 'V5_D_STATE_MATRIX.png', 'V5_D_30_PERCENT_THUMBNAIL_MATRIX.png', 'V5_D_BLUR_MATRIX.png']) assert.match(boards, new RegExp(file.replace('.', '\\.')))
})
