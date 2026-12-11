import { assertFrozenColors } from './helpers/final-product-style.mjs'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = file => readFile(new URL(file, import.meta.url), 'utf8')
const files = {
  page: '../src/presentation/pages/expert/ProfessionalToolPage.vue',
  header: '../src/presentation/components/expert/ProfessionalApplicationHeader.vue',
  stages: '../src/presentation/components/expert/ProfessionalStageAwareness.vue',
  workbench: '../src/presentation/components/expert/ProfessionalWorkbench.vue',
  section: '../src/presentation/components/expert/ProfessionalWorkbenchSection.vue',
  asset: '../src/presentation/components/expert/InputAssetSelector.vue',
  parameters: '../src/presentation/components/expert/StandardParameters.vue',
  submit: '../src/presentation/components/expert/SubmitArea.vue',
  shell: '../src/presentation/layouts/AppShell.vue',
  routes: '../src/router/routes.ts',
  routeTypes: '../src/router/types.ts',
  tokens: '../src/design/tokens.css',
}
const source = Object.fromEntries(await Promise.all(Object.entries(files).map(async ([key, file]) => [key, await read(file)])))

test('production API uses semantic professional-tool vocabulary', () => {
  const affectedProduction = Object.values(source).join('\n')
  assert.doesNotMatch(affectedProduction, /flagship|variant-d|prototype/i)
  assert.match(source.page, /ProfessionalApplicationHeader[\s\S]*ProfessionalStageAwareness[\s\S]*ProfessionalWorkbenchSection/)
  assert.match(source.asset, /compactStatus/)
  assert.match(source.parameters, /doseControl/)
  assert.match(source.submit, /executionBar/)
  assert.doesNotMatch(source.page, /UniversalProfessionalToolPage/)
})

test('professional visual roles are centralized without changing global V2 meanings', () => {
  for (const role of ['canvas', 'identity', 'accent', 'divider', 'text-secondary', 'control-border', 'control-focus', 'ready', 'attention', 'execution-surface']) {
    assert.match(source.tokens, new RegExp(`--v2-professional-${role}`))
  }
  for (const component of ['page', 'header', 'stages', 'workbench', 'section', 'asset', 'parameters', 'submit']) {
    assertFrozenColors(source[component], [files[component].replace('../', '')])
  }
})

test('shell context behavior is a semantic route policy rather than an RGB exception', () => {
  assert.match(source.routeTypes, /contextPanel\?: 'persistent' \| 'drawer' \| 'task-state-only'/)
  assert.match(source.routes, /name: ROUTE_NAMES\.expertRgb[\s\S]*contextPanel: 'task-state-only'/)
  assert.match(source.routes, /name: ROUTE_NAMES\.expertMultispectral[\s\S]*contextPanel: 'task-state-only'/)
  assert.match(source.shell, /route\.meta\.contextPanel === 'persistent'/)
  assert.doesNotMatch(source.shell, /ROUTE_NAMES\.expertRgb/)
  assert.match(source.page, /data-context-policy="task-state-only"/)
})

test('M3M adapts the grammar around a distinct truth-safe data qualification boundary', () => {
  assert.match(source.page, /state\.config\.value\.key === 'rgb' \|\| isMultispectral\.value/)
  assert.match(source.page, /多光谱影像[\s\S]*数据资格[\s\S]*处方控制/)
  assert.match(source.page, /影像已选择不代表波段信息已经可信确认/)
  assert.match(source.page, /模型服务[\s\S]*执行准备/)
  assert.match(source.page, /当前页面没有波段确认操作/)
  assert.doesNotMatch(source.page, /确认波段.*(?:button|@click)|R\/G\/RE\/NIR|RGB 回退|强制执行/)
})

test('truth-safe task and result handoffs remain driven by real state', () => {
  assert.match(source.submit, /v-if="hasExistingTask"/)
  assert.match(source.submit, /v-if="hasExistingResult"/)
  assert.doesNotMatch(source.page, /fake|mockTask|mockResult/i)
})
