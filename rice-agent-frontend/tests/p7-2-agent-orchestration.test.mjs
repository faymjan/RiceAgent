import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const execution = await vite.ssrLoadModule('/src/adapters/assistantExecution.ts')
const orchestration = await vite.ssrLoadModule('/src/adapters/assistantOrchestration.ts')
const service = await vite.ssrLoadModule('/src/presentation/services/assistantExecution.ts')
const read = path => readFile(path, 'utf8')

const decision = (decision_type, updates = {}) => ({
  decision_type,
  explicit_tool_requested: false,
  selected_tool: null,
  candidate_tools: [],
  eligible_tools: [],
  ineligible_tools: [],
  decision_basis: [],
  fresh_execution_required: false,
  existing_result: null,
  existing_result_candidates: [],
  user_choice_required: false,
  human_explanation: '',
  ...updates,
})
const raw = (orchestration_decision, updates = {}) => ({
  task_type: 'AUTO_REMOTE_SENSING_FERTILIZATION',
  selected_algorithms: [],
  eligibility: [],
  execution_status: 'plan_ready',
  execution_steps: [],
  task_ids: [],
  result_ids: [],
  warnings: [],
  blocked_reasons: [],
  answer: '',
  safety_status: 'passed',
  orchestration_decision,
  action_plan: { plan_required: false, plan_type: 'none', runtime_status: 'STATIC', steps: [] },
  ...updates,
})

test('1 trusted reuse decision maps to completed user state', () => {
  const mapped = execution.mapAssistantExecution(raw(decision('REUSE_EXISTING_RESULT', { existing_result: { result_id: 'result-1', task_id: 'task-1', tool_key: 'rgb_fertilization', user_label: 'RGB 追肥工具' }, human_explanation: '已找到当前田块已有的可信结果。' }), { result_ids: ['result-1'], execution_status: 'existing_result_reused' }))
  assert.equal(mapped.status, 'complete')
  assert.match(mapped.title, /可复用的可信结果/)
  assert.match(mapped.toolSelection.message, /可信结果/)
})

test('2 fresh execution decision is shown without deleting history', () => {
  const mapped = execution.mapAssistantExecution(raw(decision('EXECUTE_SELECTED_TOOL', { selected_tool: 'rgb_fertilization', eligible_tools: ['rgb_fertilization'], decision_basis: ['ONLY_ELIGIBLE_TOOL', 'FRESH_EXECUTION_REQUEST'], fresh_execution_required: true, human_explanation: '将重新执行分析。' }), { selected_algorithms: ['rgb_fertilization'], eligibility: [{ algorithm_key: 'rgb_fertilization', eligible: true, reason_codes: [] }], execution_status: 'ready_to_execute' }))
  assert.match(mapped.title, /重新执行/)
  assert.doesNotMatch(mapped.message, /删除|覆盖旧结果/)
})

test('3 explicit backend choice drives explanation', () => {
  const mapped = execution.mapAssistantExecution(raw(decision('EXECUTE_SELECTED_TOOL', { explicit_tool_requested: true, selected_tool: 'satellite_fertilization', eligible_tools: ['satellite_fertilization'], decision_basis: ['USER_EXPLICIT_SELECTION'], human_explanation: '将按你的指定使用卫星追肥工具，不会自动切换其他工具。' }), { selected_algorithms: ['satellite_fertilization'], eligibility: [{ algorithm_key: 'satellite_fertilization', eligible: true, reason_codes: [] }] }))
  assert.equal(mapped.toolSelection.explicitChoice, true)
  assert.match(mapped.toolSelection.message, /不会自动切换/)
})

test('4 ambiguous candidates render only backend-authorized choices', () => {
  const candidates = [
    { tool_key: 'rgb_fertilization', user_label: 'RGB 追肥工具', data_source_label: 'RGB 无人机影像', eligible: true, reason_codes: [] },
    { tool_key: 'satellite_fertilization', user_label: '卫星追肥工具', data_source_label: '卫星影像', eligible: true, reason_codes: [] },
    { tool_key: 'multispectral_fertilization', user_label: '多光谱追肥工具', data_source_label: '多光谱影像', eligible: false, reason_codes: ['BAND_MAPPING_UNRESOLVED'] },
  ]
  const mapped = execution.mapAssistantExecution(raw(decision('NEEDS_USER_CHOICE', { candidate_tools: candidates, eligible_tools: ['rgb_fertilization', 'satellite_fertilization'], ineligible_tools: [candidates[2]], decision_basis: ['USER_CHOICE_REQUIRED'], user_choice_required: true, human_explanation: '当前有多种符合条件的分析方式，需要你选择一种。' }), { eligibility: candidates.map(item => ({ algorithm_key: item.tool_key, eligible: item.eligible, reason_codes: item.reason_codes })), execution_status: 'needs_user_choice' }))
  assert.equal(mapped.status, 'needs_attention')
  assert.deepEqual(mapped.toolSelection.choices.map(item => item.toolKey), ['rgb_fertilization', 'satellite_fertilization'])
})

test('5 no eligible decision exposes recovery state without fallback claim', () => {
  const mapped = execution.mapAssistantExecution(raw(decision('NO_ELIGIBLE_TOOL', { explicit_tool_requested: true, selected_tool: 'multispectral_fertilization', decision_basis: ['USER_EXPLICIT_SELECTION', 'NO_ELIGIBLE_TOOL'], human_explanation: '指定工具不满足条件，未切换其他工具。' }), { eligibility: [{ algorithm_key: 'multispectral_fertilization', eligible: false, reason_codes: ['BAND_MAPPING_UNRESOLVED'] }], execution_status: 'input_incomplete' }))
  assert.equal(mapped.status, 'needs_attention')
  assert.match(mapped.message, /未切换/)
  assert.doesNotMatch(mapped.message, /改用 RGB/)
})

test('6 structured backend action plan is rendered as static plan', () => {
  const response = raw(decision('NEEDS_USER_CHOICE'), { action_plan: { plan_required: true, plan_type: 'conditional_analysis', runtime_status: 'STATIC', steps: [{ step_key: 'resolve_context', user_label: '确认当前田块' }, { step_key: 'check_eligibility', user_label: '检查分析条件' }] } })
  const mapped = execution.mapAssistantExecution(response)
  assert.equal(mapped.actionPlan.visible, true)
  assert.equal(mapped.actionPlan.mode, 'MULTI_STEP')
  assert.deepEqual(mapped.actionPlan.steps.map(item => item.label), ['确认当前田块', '检查分析条件'])
})

test('7 missing action plan does not trigger frontend planner invention', () => {
  const plan = { intent: 'algorithm_request', confidence: 0.9, used_context: ['farm_context'], missing_inputs: [], recommended_next_actions: [], should_ask_clarifying_question: false, answer_strategy: '', risk_notes: [] }
  assert.equal(orchestration.mapAgentActionPlan(plan, null).visible, false)
})

test('8 simple consultation contract has no plan', () => {
  const plan = { intent: 'general_qa', confidence: 0.9, used_context: ['rag'], missing_inputs: [], recommended_next_actions: [], should_ask_clarifying_question: false, answer_strategy: '', risk_notes: [], action_plan: { plan_required: false, plan_type: 'none', runtime_status: 'STATIC', steps: [] } }
  assert.equal(orchestration.mapAgentActionPlan(plan, null).visible, false)
})

test('9 tool choice continuation sends explicit tool and fresh override to backend', async () => {
  let captured
  await service.executeAssistantIntent({ query: '生成追肥处方', farmId: 'farm', fieldId: 'field', seasonId: 'season', assetIds: ['asset'], requestedTool: 'rgb_fertilization', executionFreshness: 'FRESH_REQUIRED' }, { route: async payload => { captured = payload; return raw(decision('ANSWER_WITHOUT_TOOL')) } })
  assert.equal(captured.requested_tool, 'rgb_fertilization')
  assert.equal(captured.execution_freshness, 'FRESH_REQUIRED')
})

test('10 choice UI sends a semantic tool key instead of rerunning eligibility locally', async () => {
  const source = await read('src/presentation/components/assistant/ToolSelectionExplanation.vue')
  assert.match(source, /emit\('choose', choice\.toolKey\)/)
  assert.doesNotMatch(source, /reason_codes.*eligible|BAND_MAPPING_UNRESOLVED/)
})

test('11 Assistant handles result explanation through the orchestration route', async () => assert.match(await read('src/presentation/pages/assistant/AssistantPage.vue'), /algorithm_request' \|\| plan\?\.intent === 'result_explanation/))
test('12 reuse maps the exact backend task and result identity', async () => assert.match(await read('src/presentation/composables/useAssistantExecution.ts'), /reused\.task_id[\s\S]*reused\.result_id/))
test('13 pending lock prevents duplicate choice submit', async () => assert.match(await read('src/presentation/composables/useAssistantExecution.ts'), /inFlight\.has\(inFlightKey\)[\s\S]*inFlight\.add\(inFlightKey\)[\s\S]*inFlight\.delete\(inFlightKey\)/))
test('14 normal UI does not show raw decision enum', async () => assert.doesNotMatch(await read('src/presentation/components/assistant/ToolSelectionExplanation.vue'), /REUSE_EXISTING_RESULT|NEEDS_USER_CHOICE|ONLY_ELIGIBLE_TOOL/))
test('15 decision enum remains available only in advanced details', async () => assert.match(await read('src/adapters/assistantExecution.ts'), /label: 'Decision'[\s\S]*decision_type/))
test('16 frontend does not define a tool ranking policy', async () => assert.doesNotMatch(`${await read('src/adapters/assistantExecution.ts')}\n${await read('src/presentation/services/assistantExecution.ts')}`, /TOOL_SCORE|ACCURACY_SCORE|PREFERRED_TOOL_ORDER|RGB_PRIORITY/))
test('17 frontend does not average or fuse tool results', async () => assert.doesNotMatch(`${await read('src/adapters/assistantExecution.ts')}\n${await read('src/adapters/assistantOrchestration.ts')}`, /average_results|fusion_result|融合剂量|自动平均/i))
test('18 frontend defines no result freshness window', async () => assert.doesNotMatch(`${await read('src/adapters/assistantExecution.ts')}\n${await read('src/presentation/services/assistantExecution.ts')}`, /7天|30天|seven.days|thirty.days/i))
test('19 candidate buttons use factual data labels only', async () => assert.doesNotMatch(await read('src/presentation/components/assistant/ToolSelectionExplanation.vue'), /更准确|效果更好|优先算法/))
test('20 action plan has no provider key or lifecycle trace', async () => assert.doesNotMatch(await read('src/presentation/components/assistant/AgentActionPlan.vue'), /provider|tool_key|lifecycle|workflow trace/i))
test('21 execution response fields remain optional for backward compatibility', async () => { const source = await read('src/api/agentRouting.ts'); assert.match(source, /orchestration_decision\?:/); assert.match(source, /action_plan\?:/) })
test('22 execution tests use the injected transport seam', async () => {
  let calls = 0
  await service.executeAssistantIntent({ query: '测试', farmId: 'farm', fieldId: 'field', seasonId: 'season', assetIds: [] }, { route: async () => { calls += 1; return raw(decision('ANSWER_WITHOUT_TOOL')) } })
  assert.equal(calls, 1)
})
