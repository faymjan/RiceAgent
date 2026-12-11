import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(path, import.meta.url), 'utf8')
const [types, api, services, state, page, workbench, backendContract] = await Promise.all([
  read('../src/types/agentAlgorithmTools.ts'),
  read('../src/api/agentAlgorithmTools.ts'),
  read('../src/presentation/services/expertTools.ts'),
  read('../src/presentation/composables/useExpertTool.ts'),
  read('../src/presentation/pages/expert/ProfessionalToolPage.vue'),
  read('../src/presentation/components/expert/CultivationProfessionalWorkbench.vue'),
  read('./fixtures/p5-visual-harness.ts'),
])

test('single and multi modes are real domain state', () => {
  assert.match(state, /CultivationSelectionMode = 'SINGLE_FIELD' \| 'MULTI_FIELD'/)
  assert.match(workbench, /role="radiogroup"/)
  assert.match(workbench, /\{\{ selectedFieldIds\.length \}\} 个田块/)
})

test('sampling options and binding use real backend endpoints', () => {
  assert.match(api, /cultivation\/sampling-options/)
  assert.match(api, /cultivation\/sampling-bindings/)
  assert.match(services, /getCultivationSamplingOptions/)
  assert.match(services, /putCultivationSamplingBinding/)
})

test('all six governed sample values have typed and visible identity', () => {
  for (const key of [
    'ph',
    'organic_matter_g_kg',
    'total_n_g_kg',
    'alkali_hydrolyzable_n_mg_kg',
    'available_p_mg_kg',
    'available_k_mg_kg',
  ]) {
    assert.match(types, new RegExp(key))
    assert.match(workbench, new RegExp(key))
  }
})

test('single bound field eligibility remains server-owned', () => {
  assert.match(state, /cultivationPreflight\.value\?\.can_submit/)
  assert.match(state, /eligibility\.value\?\.canSubmit/)
  assert.doesNotMatch(state, /eligible\s*=\s*Boolean\([^)]*current_sampling_point_id/)
})

test('missing sample is sent to server preflight without a local substitute', () => {
  assert.match(state, /current_sampling_point_id/)
  assert.match(state, /effective_sampling_point_id:[\s\S]*\?\? null/)
  assert.doesNotMatch(state, /个田块尚未明确绑定有效采样数据/)
  assert.match(workbench, /每个田块使用一份已保存的采样记录，六项指标缺一不可/)
})

test('multi all-ready payload sends exact per-field IDs', () => {
  assert.match(state, /selected_fields: currentCultivationSelections\(\)/)
  assert.match(state, /field_id: fieldId[\s\S]*effective_sampling_point_id:/)
  assert.match(backendContract, /requestBody\.selected_fields/)
})

test('one or multiple blocked fields disable the batch action', () => {
  assert.match(types, /blocked_fields: string\[\]/)
  assert.match(types, /can_submit: boolean/)
  assert.match(workbench, /整批提交已阻断/)
  assert.match(workbench, /任一阻断都不会创建子任务/)
})

test('deselect after preflight triggers a real re-preflight', () => {
  assert.match(state, /const hadPreflight = Boolean\(cultivationPreflight\.value\)/)
  assert.match(state, /selectedCultivationFieldIds\.value = selected[\s\S]*if \(hadPreflight && canCheck\.value\) await checkEligibility\(\)/)
})

test('no local fallback or cross-field sample reuse exists', () => {
  assert.doesNotMatch(state, /nearest|adjacent|average|mean|fallbackSample|defaultSample/i)
  assert.match(state, /cultivationSamplingOptions\.value\[fieldId\]\?\.current_sampling_point_id/)
  assert.match(state, /系统不会使用其他田块或默认采样数据替代/)
})

test('five explicit business inputs are required and no defaults are populated', () => {
  for (const key of [
    'target_yield_kg_per_mu',
    'seed_purity_percent',
    'germination_rate_percent',
    'emergence_rate_percent',
    'thousand_grain_weight_g',
  ]) assert.match(state, new RegExp(`${key}: null`))
  assert.match(workbench, /目标密度/)
})

test('create request includes stable idempotency identity', () => {
  assert.match(types, /idempotency_key\?: string \| null/)
  assert.match(state, /cultivationIdempotencyKey \|\|= newIdempotencyKey\(\)/)
  assert.match(state, /idempotency_key: cultivationIdempotencyKey/)
})

test('batch and child task handoff preserve per-field identity', () => {
  assert.match(types, /interface CultivationChildTaskState[\s\S]*field_id:[\s\S]*effective_sampling_point_id:[\s\S]*registry_task_id:[\s\S]*result_id\?:/)
  assert.match(state, /response\.batch_id[\s\S]*cultivationBatchId\.value/)
  assert.match(state, /response\.child_tasks[\s\S]*cultivationChildTasks\.value/)
  assert.match(workbench, /child\.registry_task_id/)
})

test('the component exposes exact field blockers without an engineering table wall', () => {
  assert.match(workbench, /blocker_codes/)
  assert.match(workbench, /SAMPLING_BINDING_MISSING/)
  assert.doesNotMatch(workbench, /<table|<thead|<tbody/i)
})

test('V5 shell remains one workbench without asset, map, or dose UI', () => {
  assert.match(page, /CultivationProfessionalWorkbench/)
  assert.match(workbench, /product-workspace/)
  assert.doesNotMatch(workbench, /InputAssetSelector|StandardParameters|map-canvas|USER_RANGE/)
})

test('frontend fixture records exact preflight and create payloads', () => {
  assert.match(backendContract, /__cultivationContractRequests/)
  assert.match(backendContract, /contractRequests\.push/)
  assert.match(backendContract, /alg_task_cult_child_/)
})

test('the reopened Cultivation workflow has exactly five stages', () => {
  const stageRows = workbench.match(/id="cultivation-stage-(?:scope|sampling|inputs|preflight|execution)"/g) || []
  assert.equal(stageRows.length, 5)
})

test('the five-stage product copy contains no server or implementation terminology', () => {
  for (const id of ['scope','sampling','inputs','preflight','execution']) assert.match(workbench, new RegExp(`id="cultivation-stage-${id}"`))
  for (const [label, pattern] of [
    ['Selected', />\s*Selected|· Selected/],
    ['Ready', />\s*Ready\s*</],
    ['Blocked', />\s*Blocked\s*</],
    ['Batch', /· Batch/],
    ['server wording', /服务器逐田块核验|服务器核验通过/],
    ['implementation chain', /field → binding → sample → algorithm input/],
    ['blocked field', /blocked field/],
  ]) assert.doesNotMatch(workbench, pattern, `product copy leaked: ${label}`)
  assert.match(workbench, /全部田块满足提交条件/)
})

test('multi-field rows are compact by default and disclose six values progressively', () => {
  assert.match(workbench, /currentRow = computed/)
  assert.match(workbench, /class="pw-field-rail"/)
  assert.match(workbench, /soilValue\(metric.key\)/)
  assert.match(workbench, /:aria-expanded="sourceOpen"/)
  assert.doesNotMatch(workbench, /<table|<thead|<tbody/i)
})

test('the client enforces the frozen 1-to-100 selected-field boundary', () => {
  assert.match(state, /CULTIVATION_FIELD_SELECTION_MAX = 100/)
  assert.match(state, /selectedCultivationFieldIds\.value\.length >= CULTIVATION_FIELD_SELECTION_MAX/)
  assert.match(state, /每次最多选择 \$\{CULTIVATION_FIELD_SELECTION_MAX\} 个田块/)
  assert.match(workbench, /aria-label="筛选田块"/)
  assert.match(workbench, /filteredFields/)
  assert.match(workbench, /移出本次/)
})

test('the review harness provides a test-only twelve-field scale proof with three blockers', () => {
  assert.match(backendContract, /stressFieldCount = fixtureState === 'cultivation-scale-100' \? 100 : 12/)
  assert.match(backendContract, /Array\.from\(\{ length: stressFieldCount \}/)
  assert.match(backendContract, /testOnlyStressFixture = 'true'/)
  assert.match(backendContract, /\[3, 7, 11\]\.includes\(number\)/)
  assert.match(backendContract, /cultivation-scale-ready/)
  assert.match(backendContract, /cultivation-scale-blocked/)
  assert.match(backendContract, /cultivation-scale-100/)
})
