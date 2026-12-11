/** TEST ONLY: authenticated P5 Professional Tools review runtime; production components mount unchanged. */
import { createApp, nextTick, watch } from 'vue'
import App from '../../src/App.vue'
import router from '../../src/router'
import { pinia } from '../../src/stores'
import { useAuthStore } from '../../src/stores/auth'
import '../../src/design/tokens.css'
import '../../src/styles/global.css'

const params = new URLSearchParams(window.location.search)
const requestedRoute = params.get('route') || '/expert'
const fixtureState = params.get('fixtureState') || ''
const isCultivationScaleFixture = ['cultivation-scale-ready', 'cultivation-scale-blocked', 'cultivation-scale-100'].includes(fixtureState)
const nativeFetch = window.fetch.bind(window)
const requestedTool = requestedRoute.includes('phenology') ? 'phenology' : requestedRoute.includes('multispectral') ? 'multispectral_fertilization' : requestedRoute.includes('satellite') ? 'satellite_fertilization' : requestedRoute.includes('rgb') ? 'rgb_fertilization' : 'cultivation'
const requestedCapability = requestedTool === 'phenology' ? 'phenology_prediction' : requestedTool === 'cultivation' ? 'cultivation_plan' : 'fertilizer_prescription_analysis'
const existingFixture = requestedTool === 'phenology'
  ? { taskId: 'alg_task_phenology001', resultId: 'alg_result_phenology001', numericResultAllowed: false }
  : { taskId: 'alg_task_cultivation001', resultId: 'alg_result_cultivation001', numericResultAllowed: true }
document.documentElement.dataset.p5ReviewStage = 'booting'

type ContractRequest = { url: string; method: string; body: Record<string, unknown> | null }
const contractRequests: ContractRequest[] = []
const boundSampleOverrides = new Map<string, string>()
;(window as unknown as { __cultivationContractRequests: ContractRequest[] }).__cultivationContractRequests = contractRequests
const cultivationFarmId = 'farm_visual_001'
const cultivationFieldNames: Record<string, string> = {
  field_visual_001: '东区一号田',
  field_visual_002: '北片试验田（高标准农田水稻新品种示范区）',
  field_visual_003: '西侧育种田',
}
const stressFieldCount = fixtureState === 'cultivation-scale-100' ? 100 : 12
const stressFields = Array.from({ length: stressFieldCount }, (_, index) => {
  const number = index + 1
  const fieldId = `field_stress_${String(number).padStart(3, '0')}`
  cultivationFieldNames[fieldId] = `规模验证田块 ${String(number).padStart(2, '0')}`
  return {
    field_id: fieldId,
    farm_id: cultivationFarmId,
    field_name: cultivationFieldNames[fieldId],
    field_code: `S-${String(number).padStart(2, '0')}`,
    area_mu: Number((40 + number * 3.2).toFixed(1)),
    soil_type: '水稻土',
    irrigation_type: '渠灌',
    created_at: '2026-08-21T08:30:00+08:00',
    updated_at: '2026-08-21T08:30:00+08:00',
  }
})
if (isCultivationScaleFixture) document.body.dataset.testOnlyStressFixture = 'true'

const sampleNumber = (fieldId: string) => Number(fieldId.match(/(\d+)$/)?.[1]) || 1
function cultivationSamplingOptions(fieldId: string) {
  const number = sampleNumber(fieldId)
  const blockedByScenario = (fixtureState === 'cultivation-single-blocked' && fieldId === 'field_visual_001')
    || (fixtureState === 'cultivation-multi-blocked' && fieldId === 'field_visual_002')
    || (fixtureState === 'cultivation-scale-blocked' && [3, 7, 11].includes(number))
  const sampleId = `sample_visual_${String(number).padStart(3, '0')}`
  const current = boundSampleOverrides.get(fieldId) || (blockedByScenario ? null : sampleId)
  return {
    farm_id: cultivationFarmId,
    field_id: fieldId,
    season_id: 'season_visual_001',
    current_binding_id: current ? `binding_visual_${String(number).padStart(3, '0')}` : null,
    current_sampling_point_id: current,
    candidates: [{
      sampling_point_id: sampleId,
      sample_code: `YC-2026-${String(number).padStart(3, '0')}`,
      sampled_at: `2026-08-${String(Math.min(number + 1, 28)).padStart(2, '0')}`,
      source_file: `soil-${number}.csv`,
      confidence_level: 'high',
      need_manual_review: false,
      status: 'VALID',
      blocker_codes: [],
      values: {
        ph: Number((6.2 + number / 10).toFixed(1)),
        organic_matter_g_kg: 24 + number,
        total_n_g_kg: Number((1.3 + number / 10).toFixed(1)),
        alkali_hydrolyzable_n_mg_kg: 88 + number,
        available_p_mg_kg: 16 + number,
        available_k_mg_kg: 126 + number,
      },
    }],
  }
}

function cultivationRecommendation(body: Record<string, unknown>) {
  const selected = Array.isArray(body.selected_fields) ? body.selected_fields as Array<Record<string, unknown>> : []
  const rows = selected.map(item => {
    const fieldId = String(item.field_id || '')
    const options = cultivationSamplingOptions(fieldId)
    const sampleId = typeof item.effective_sampling_point_id === 'string' ? item.effective_sampling_point_id : null
    const eligible = Boolean(sampleId && sampleId === options.current_sampling_point_id)
    const candidate = options.candidates[0]
    return {
      field_id: fieldId,
      field_name: cultivationFieldNames[fieldId] || fieldId,
      effective_sampling_point_id: sampleId,
      sample_code: eligible ? candidate.sample_code : null,
      sampled_at: eligible ? candidate.sampled_at : null,
      binding_id: eligible ? options.current_binding_id : null,
      status: eligible ? 'BOUND_VALID' : 'MISSING',
      eligible,
      blocker_codes: eligible ? [] : ['SAMPLING_BINDING_MISSING'],
      blocker_message: eligible ? '' : '必须明确选择并保存该田块的有效采样记录。',
      sample_values: eligible ? candidate.values : null,
      algorithm_input_snapshot: eligible ? { field_id: fieldId, effective_sampling_point_id: sampleId } : null,
    }
  })
  const blocked = rows.filter(row => !row.eligible).map(row => row.field_id)
  return {
    capability: 'cultivation_plan',
    status: blocked.length ? 'data_insufficient' : 'ready_to_create_task',
    recommended_algorithm_key: 'cultivation',
    reason: blocked.length ? '所选田块尚未全部就绪。' : '全部所选田块均已核验通过。',
    can_create_task: Boolean(rows.length) && !blocked.length,
    existing_task_id: null,
    existing_result_id: null,
    numeric_result_allowed: false,
    review_required: true,
    blocked_actions: [],
    limitations: [],
    next_actions: [],
    cultivation_preflight: {
      selected_count: rows.length,
      ready_count: rows.length - blocked.length,
      blocked_count: blocked.length,
      blocked_fields: blocked,
      can_submit: Boolean(rows.length) && !blocked.length,
      fields: rows,
    },
  }
}

window.fetch = async (input, init) => {
  const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url
  const method = String(init?.method || 'GET').toUpperCase()
  let requestBody: Record<string, unknown> | null = null
  if (typeof init?.body === 'string') {
    try { requestBody = JSON.parse(init.body) as Record<string, unknown> } catch { requestBody = null }
  }
  if (requestedTool === 'cultivation' && url.includes('/api/agent/algorithm-tools/cultivation/')) {
    contractRequests.push({ url, method, body: requestBody })
  }
  if (requestedTool === 'cultivation' && isCultivationScaleFixture && url.includes('/api/agent/workspace/context')) {
    const response = await nativeFetch(input, init)
    const workspace = await response.json() as Record<string, unknown>
    const sourceSeason = Array.isArray(workspace.seasons) ? workspace.seasons[0] as Record<string, unknown> : {}
    const stressSeason = { ...sourceSeason, season_id: 'season_visual_001', field_id: stressFields[0].field_id }
    return new Response(JSON.stringify({
      ...workspace,
      fields: stressFields,
      seasons: [stressSeason],
      current_field: stressFields[0],
      current_season: stressSeason,
    }), {
      status: response.status,
      headers: { 'content-type': 'application/json' },
    })
  }
  if (requestedTool === 'cultivation' && url.includes('/cultivation/sampling-options')) {
    const fieldId = new URL(url).searchParams.get('field_id') || ''
    return new Response(JSON.stringify(cultivationSamplingOptions(fieldId)), { headers: { 'content-type': 'application/json' } })
  }
  if (requestedTool === 'cultivation' && url.includes('/cultivation/sampling-bindings/') && method === 'PUT') {
    const fieldId = decodeURIComponent(url.split('/').pop() || '')
    const sampleId = String(requestBody?.effective_sampling_point_id || '')
    boundSampleOverrides.set(fieldId, sampleId)
    const options = cultivationSamplingOptions(fieldId)
    return new Response(JSON.stringify({
      binding_id: options.current_binding_id,
      farm_id: options.farm_id,
      field_id: fieldId,
      season_id: options.season_id,
      effective_sampling_point_id: sampleId,
      sample_code: options.candidates[0].sample_code,
      sampled_at: options.candidates[0].sampled_at,
      status: 'BOUND_VALID',
      updated_at: new Date().toISOString(),
    }), { headers: { 'content-type': 'application/json' } })
  }
  if (requestedTool === 'satellite_fertilization' && ['existing-task', 'existing-result'].includes(fixtureState)) throw new Error('TEST_ONLY_SATELLITE_STATE_FIXTURE_UNAVAILABLE')
  if (fixtureState === 'unauthorized' && (url.includes('/api/agent/') || url.includes('/api/algorithm-registry/'))) return new Response(JSON.stringify({ detail: 'access denied' }), { status: 403, headers: { 'content-type': 'application/json' } })
  if (fixtureState === 'degraded' && url.includes('/api/agent/algorithm-tools/health')) {
    return new Response(JSON.stringify({ status: 'degraded', services: [{ key: requestedTool, name: '受控服务', base_url: 'test-only', online: false, latency_ms: null, message: 'SERVICE_UNAVAILABLE' }] }), { headers: { 'content-type': 'application/json' } })
  }
  if (fixtureState === 'existing-result' && url.includes('/api/agent/algorithm-tools/recommend')) return new Response(JSON.stringify({ capability: requestedCapability, status: 'existing_result_available', recommended_algorithm_key: requestedTool, reason: '已有成果。', can_create_task: false, existing_task_id: existingFixture.taskId, existing_result_id: existingFixture.resultId, numeric_result_allowed: existingFixture.numericResultAllowed, review_required: requestedTool === 'phenology', blocked_actions: requestedTool === 'phenology' ? ['requires_expert_review'] : [], limitations: [], next_actions: [] }), { headers: { 'content-type': 'application/json' } })
  if (fixtureState === 'existing-task' && url.includes('/api/agent/algorithm-tools/recommend')) return new Response(JSON.stringify({ capability: 'cultivation_plan', status: 'existing_task_available', recommended_algorithm_key: 'cultivation', reason: '已有任务。', can_create_task: false, existing_task_id: 'alg_task_running001', existing_result_id: null, numeric_result_allowed: true, review_required: false, blocked_actions: [], limitations: [], next_actions: [] }), { headers: { 'content-type': 'application/json' } })
  if (fixtureState === 'completed-unreadable' && url.includes('/api/agent/algorithm-tools/recommend')) return new Response(JSON.stringify({ capability: 'cultivation_plan', status: 'existing_task_available', recommended_algorithm_key: 'cultivation', reason: '任务已完成，成果仍在当前权限范围外。', can_create_task: false, existing_task_id: 'alg_task_unreadable001', existing_result_id: null, numeric_result_allowed: false, review_required: false, blocked_actions: [], limitations: ['成果未通过当前可读性确认。'], next_actions: [] }), { headers: { 'content-type': 'application/json' } })
  if (url.includes('/api/agent/algorithm-tools/recommend')) {
    if (requestedTool === 'cultivation' && requestBody) {
      contractRequests.push({ url, method, body: requestBody })
      return new Response(JSON.stringify(cultivationRecommendation(requestBody)), { headers: { 'content-type': 'application/json' } })
    }
    return new Response(JSON.stringify({ capability: requestedCapability, status: 'ready_to_create_task', recommended_algorithm_key: requestedTool, reason: '当前授权范围和输入满足创建任务条件。', can_create_task: true, existing_task_id: null, existing_result_id: null, numeric_result_allowed: requestedTool !== 'phenology', review_required: requestedTool === 'phenology', blocked_actions: requestedTool === 'phenology' ? ['requires_expert_review'] : [], limitations: [], next_actions: [] }), { headers: { 'content-type': 'application/json' } })
  }
  if (requestedTool === 'cultivation' && url.includes('/api/agent/algorithm-tools/create-task') && requestBody) {
    contractRequests.push({ url, method, body: requestBody })
    const selected = Array.isArray(requestBody.selected_fields) ? requestBody.selected_fields as Array<Record<string, unknown>> : []
    const children = selected.map((item, index) => ({
      field_id: String(item.field_id || ''),
      effective_sampling_point_id: String(item.effective_sampling_point_id || ''),
      registry_task_id: `alg_task_cult_child_${index + 1}`,
      result_id: null,
      status: 'queued',
      error_message: null,
    }))
    return new Response(JSON.stringify({
      registry_task_id: 'alg_task_cult_batch_001',
      batch_id: 'alg_task_cult_batch_001',
      algorithm_key: 'cultivation',
      algorithm_id: 'cultivation',
      status: 'running',
      message: '栽培批次已按田块创建隔离子任务。',
      result_id: null,
      numeric_result_allowed: false,
      blocked_actions: [],
      limitations: [],
      next_actions: [],
      child_tasks: children,
      cultivation_preflight: cultivationRecommendation(requestBody).cultivation_preflight,
    }), { headers: { 'content-type': 'application/json' } })
  }
  return nativeFetch(input, init)
}

createApp(App).use(pinia).use(router).mount('#app')
await router.isReady()
await nextTick()
const authStore = useAuthStore()
if (authStore.authStatus !== 'authenticated') await new Promise<void>(resolve => { const stop = watch(() => authStore.authStatus, status => { if (status === 'authenticated') { stop(); resolve() } }, { immediate: true }) })
document.documentElement.dataset.p5ReviewStage = 'authenticated'
// App.vue owns the authenticated landing redirect. Wait until that redirect
// resolves to the normal Assistant landing route, then apply the review route.
// This is a semantic router condition, not a fixed capture delay.
document.documentElement.dataset.p5ReviewStage = 'waiting-default-route'
if (!(authStore.authStatus === 'authenticated' && router.currentRoute.value.name === 'assistant')) {
  await new Promise<void>(resolve => {
    const stop = watch(() => router.currentRoute.value.name, name => {
      if (authStore.authStatus === 'authenticated' && name === 'assistant') { stop(); resolve() }
    })
  })
}
document.documentElement.dataset.p5ReviewStage = 'opening-requested-route'
await router.replace(requestedRoute)
await nextTick()
const p5TargetSelector = requestedRoute === '/tools' || requestedRoute === '/expert'
  ? '.expert-index__rows'
  : requestedRoute === '/expert/cultivation' || requestedRoute === '/expert/phenology' || requestedRoute === '/expert/rgb' || requestedRoute === '/expert/multispectral' || requestedRoute === '/expert/satellite'
    ? '.professional-workbench'
    : '.data-readiness'
const p5Target = document.querySelector<HTMLElement>(p5TargetSelector)
if (!p5Target) throw new Error(`P5 visual target did not mount: ${p5TargetSelector}`)
p5Target.dataset.visualReady = String(router.currentRoute.value.name || 'professional-tool')
document.body.dataset.visualRoute = String(router.currentRoute.value.name || '')
document.body.dataset.visualState = 'ready'
document.documentElement.dataset.p5ReviewReady = 'true'
document.documentElement.dataset.p5ReviewStage = 'ready'
