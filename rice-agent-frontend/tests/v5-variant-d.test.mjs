import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const page = await readFile(new URL('../src/presentation/pages/expert/ProfessionalToolPage.vue', import.meta.url), 'utf8')
const parameters = await readFile(new URL('../src/presentation/components/expert/StandardParameters.vue', import.meta.url), 'utf8')
const asset = await readFile(new URL('../src/presentation/components/expert/InputAssetSelector.vue', import.meta.url), 'utf8')
const submit = await readFile(new URL('../src/presentation/components/expert/SubmitArea.vue', import.meta.url), 'utf8')
const capture = await readFile(new URL('./v5-variant-d-capture.mjs', import.meta.url), 'utf8')
const boards = await readFile(new URL('./v5-variant-d-boards.mjs', import.meta.url), 'utf8')

test('Variant D remains the RGB grammar baseline while authorized M3M, Cultivation, Phenology, and Satellite compositions reuse the workbench capability', () => {
  assert.match(page, /const isMultispectral = computed\(\(\) => state\.config\.value\.key === 'multispectral'\)/)
  assert.match(page, /const isCultivation = computed\(\(\) => state\.config\.value\.key === 'cultivation'\)/)
  assert.match(page, /const isPhenology = computed\(\(\) => state\.config\.value\.key === 'phenology'\)/)
  assert.match(page, /const isSatellite = computed\(\(\) => state\.config\.value\.key === 'satellite'\)/)
  assert.match(page, /const usesProfessionalWorkbench = computed\(\(\) => state\.config\.value\.key === 'rgb' \|\| isMultispectral\.value \|\| isCultivation\.value \|\| isPhenology\.value \|\| isSatellite\.value\)/)
  assert.match(page, /v-else-if="usesProfessionalWorkbench" class="professional-tool-workspace"/)
  assert.match(page, /<SpatialPrescriptionWorkflow v-else>/)
})

test('Variant D removes the second sidebar and marketing hero', () => {
  assert.match(page, /class="professional-breadcrumb"/)
  assert.match(page, /<ProfessionalApplicationHeader/)
  assert.doesNotMatch(page, /marketing-hero|workbench__decision|运行控制台/)
  assert.doesNotMatch(page, /local-rail|tool-rail/)
})

test('Variant D keeps a continuous three-stage professional workbench', () => {
  assert.match(page, /id="professional-stage-scope"/)
  assert.match(page, /id="professional-stage-asset"/)
  assert.match(page, /id="professional-stage-parameters"/)
  assert.match(page, /ProfessionalStageAwareness/)
  assert.match(page, /scrollIntoView/)
})

test('Variant D deduplicates Ready execution semantics', () => {
  assert.match(submit, /statusTitle/)
  assert.match(submit, /summary/)
  assert.match(page, /已满足执行条件/)
  assert.match(page, /<SubmitArea execution-bar/)
  assert.doesNotMatch(page, /执行前校对|当前输入可以用于分析|数据准备度/)
})

test('Variant D refines AUTO and USER_RANGE without changing their domain grammar', () => {
  assert.match(parameters, /emit\('mode', 'AUTO'\)/)
  assert.match(parameters, /emit\('mode', 'USER_RANGE'\)/)
  assert.match(parameters, /自动计算/)
  assert.match(parameters, /推荐/)
  assert.match(parameters, /kg\/亩/)
  assert.match(parameters, /box-shadow: inset 2px 0 0 var\(--v2-professional-accent\)/)
})

test('Variant D selected asset uses green as a status signal, not a large fill', () => {
  assert.match(asset, /asset-selector--compact-status/)
  assert.match(asset, /box-shadow: inset 2px 0 0 var\(--v2-color-field-primary\)/)
  assert.match(asset, /已登记/)
  assert.match(asset, /可用于分析|selected\.message/)
})

test('Variant D preserves an on-demand sidecar policy without a Ready rail', () => {
  assert.match(page, /data-context-policy="task-state-only"/)
  assert.doesNotMatch(page, /<aside/)
})

test('Variant D capture enforces 1440, no rail, no hero and full first-screen completion', () => {
  assert.match(capture, /width: 1440, height: 900/)
  assert.match(capture, /secondSidebarCount/)
  assert.match(capture, /marketingHeroPresent/)
  assert.match(capture, /fullyAboveFold/)
  assert.match(capture, /cardAsLayoutCrutchCount/)
})

test('Variant D review boards compare Baseline, V4.1, A and D at 30 percent and blur', () => {
  assert.match(boards, /Baseline[\s\S]*V4\.1[\s\S]*Variant A[\s\S]*Variant D/)
  assert.match(boards, /panelWidth: 432, imageHeight: 270/)
  assert.match(boards, /blur\(7px\)/)
})
