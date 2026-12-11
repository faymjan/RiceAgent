import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = file => readFile(new URL(file, import.meta.url), 'utf8')
const [page, submit, button, stages, parameters, harness, capture, boards] = await Promise.all([
  read('../src/presentation/pages/expert/ProfessionalToolPage.vue'),
  read('../src/presentation/components/expert/SubmitArea.vue'),
  read('../src/design/components/AppButton.vue'),
  read('../src/presentation/components/expert/ProfessionalStageAwareness.vue'),
  read('../src/presentation/components/expert/StandardParameters.vue'),
  read('./fixtures/p5-visual-harness.ts'),
  read('./v5-m3m-finalization-capture.mjs'),
  read('./v5-m3m-finalization-boards.mjs'),
])

test('M3M keeps the authoritative three-stage model with qualification integrated into stage 02', () => {
  assert.match(page, /label: '生产范围'/)
  assert.match(page, /label: '多光谱与资格'/)
  assert.match(page, /label: '处方控制'/)
  assert.doesNotMatch(page, /four-stage|第四阶段|波段确认步骤/)
  assert.match(capture, /authoritativeStageCount: 3/)
  assert.match(capture, /01 生产范围 -> 02 多光谱与资格 -> 03 处方控制/)
})

test('qualification boundary reflows without introducing a route-specific DOM tree or visual token', () => {
  assert.match(page, /@media \(max-width: 1199px\)[\s\S]*\.m3m-qualification \{ grid-template-columns: minmax\(0, 1fr\); \}/)
  assert.match(page, /@media \(max-width: 768px\)[\s\S]*\.m3m-qualification__facts \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}/)
  assert.doesNotMatch(page, /--(?:v2|app)-m3m-/)
  assert.doesNotMatch(page, /route\.(?:name|path)[\s\S]*multispectral/)
})

test('shared execution bar makes a real disabled secondary action visually explicit', () => {
  assert.match(submit, /:disabled="!canCheck"/)
  assert.match(button, /:disabled="disabled \|\| loading"/)
  assert.match(submit, /\.app-button--secondary:disabled[\s\S]*surface-subtle[\s\S]*cursor: not-allowed/)
  assert.doesNotMatch(submit, /multispectral|M3M|m3m/)
})

test('USER_RANGE retains radio, label, unit and validation accessibility semantics', () => {
  assert.match(parameters, /role="radiogroup"/)
  assert.match(parameters, /role="radio"/)
  assert.match(parameters, /aria-checked/)
  assert.match(parameters, /name="min_rate_kg_per_mu"/)
  assert.match(parameters, /name="max_rate_kg_per_mu"/)
  assert.match(parameters, /aria-invalid/)
  assert.match(parameters, /aria-describedby/)
  assert.match(parameters, /role="alert"/)
  assert.match(parameters, /kg\/亩/)
  assert.match(stages, /aria-current/)
  assert.match(stages, /:focus-visible/)
})

test('truth-safe harness supports service unavailability without inventing band confirmation', () => {
  assert.match(harness, /fixtureState === 'degraded'/)
  assert.match(harness, /online: false/)
  assert.match(capture, /M3M_SERVICE_UNAVAILABLE/)
  assert.match(capture, /serviceUnavailableVisualFixture: 'PASS'/)
  for (const state of ['readyVisualFixture', 'runningVisualFixture', 'resultVisualFixture']) assert.match(capture, new RegExp(`${state}: 'BLOCKED_REAL_STATE_REQUIRED'`))
})

test('capture and review boards cover all required responsive and state evidence', () => {
  assert.match(capture, /\[\[1920, 1080\], \[1440, 900\], \[1024, 768\], \[768, 1024\], \[390, 844\]\]/)
  assert.match(capture, /V5_M3M_FINAL_AUTO_\$\{width\}\.png/)
  for (const file of ['V5_M3M_FINAL_USER_RANGE_1440.png', 'V5_M3M_FINAL_USER_RANGE_390.png', 'V5_M3M_FINAL_USER_RANGE_INVALID_1440.png', 'V5_M3M_FINAL_USER_RANGE_INVALID_390.png']) assert.match(capture, new RegExp(file.replace('.', '\\.')))
  for (const audit of ['horizontalOverflow', 'bottomNavOcclusion', 'defaultFocusTag', 'touchTargetsPass', 'stageFocusVisible', 'radioFocusVisible', 'disabledHoverStable', 'eligibilityCheckContrast']) assert.match(capture, new RegExp(audit))
  for (const file of ['V5_M3M_FINAL_RESPONSIVE_MATRIX.png', 'V5_M3M_FINAL_STATE_MATRIX.png', 'V5_M3M_FINAL_30_PERCENT_MATRIX.png', 'V5_M3M_FINAL_BLUR_MATRIX.png', 'V5_M3M_FINAL_1440_BEFORE_AFTER.png', 'V5_M3M_FINAL_RGB_REGRESSION_MATRIX.png']) assert.match(boards, new RegExp(file.replace('.', '\\.')))
})
