import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after, beforeEach } from 'node:test'
import { createPinia, setActivePinia } from 'pinia'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())

const executionAdapter = await vite.ssrLoadModule('/src/adapters/assistantExecution.ts')
const resultAdapter = await vite.ssrLoadModule('/src/adapters/assistantResult.ts')
const evidenceAdapter = await vite.ssrLoadModule('/src/adapters/evidence.ts')
const safetyAdapter = await vite.ssrLoadModule('/src/adapters/assistantSafety.ts')
const executionService = await vite.ssrLoadModule('/src/presentation/services/assistantExecution.ts')
const conversationService = await vite.ssrLoadModule('/src/presentation/services/ruleAwareConversation.ts')
const ruleAwareApi = await vite.ssrLoadModule('/src/api/ruleAware.ts')
const conversationModule = await vite.ssrLoadModule('/src/stores/conversation.ts')
const contextModule = await vite.ssrLoadModule('/src/stores/context.ts')

const read = path => readFile(path, 'utf8')
const routes = await read('src/router/routes.ts')
const page = await read('src/presentation/pages/assistant/AssistantPage.vue')
const homeComponent = await read('src/presentation/components/assistant/WorkbenchHome.vue')
const messageComponent = await read('src/presentation/components/assistant/ConversationMessage.vue')
const advancedComponent = await read('src/presentation/components/assistant/AdvancedDetailsDrawer.vue')
const allNewAssistantSource = (await Promise.all([
  'src/presentation/pages/assistant/AssistantPage.vue',
  'src/presentation/components/assistant/ConversationSidebar.vue',
  'src/presentation/components/assistant/AssistantContextBar.vue',
  'src/presentation/components/assistant/AssistantContextPanel.vue',
  'src/presentation/components/assistant/WorkbenchHome.vue',
  'src/presentation/components/assistant/ConversationThread.vue',
  'src/presentation/components/assistant/ConversationMessage.vue',
  'src/presentation/components/assistant/AssistantComposer.vue',
  'src/presentation/components/assistant/ExecutionCard.vue',
  'src/presentation/components/assistant/AssistantResultCard.vue',
  'src/presentation/components/assistant/EvidenceDrawer.vue',
  'src/presentation/components/assistant/AdvancedDetailsDrawer.vue',
].map(read))).join('\n')

beforeEach(() => setActivePinia(createPinia()))

class MemoryStorage {
  constructor() { this.values = new Map() }
  getItem(key) { return this.values.has(key) ? this.values.get(key) : null }
  setItem(key, value) { this.values.set(key, String(value)) }
  removeItem(key) { this.values.delete(key) }
}

const farm = { farm_id: 'farm_1', org_id: 'org_1', farm_name: '测试农场', created_at: '', updated_at: '' }
const field = { field_id: 'field_1', farm_id: 'farm_1', field_name: '三号田', created_at: '', updated_at: '' }
const season = { season_id: 'season_1', farm_id: 'farm_1', field_id: 'field_1', season_name: '2026 水稻季', year: 2026, crop: 'rice', created_at: '', updated_at: '' }
const workspaceCatalog = { farms: [farm], fields: [field], seasons: [season], assets: [], recent_results: [], recent_tasks: [] }
const routeResponse = {
  task_type: 'FERTILIZER_PRESCRIPTION', selected_algorithms: ['rgb_fertilization'],
  eligibility: [{ algorithm_key: 'rgb_fertilization', eligible: true, reason_codes: [] }],
  execution_status: 'SUCCEEDED', execution_steps: [{ step_id: 'step_1', algorithm_key: 'rgb_fertilization', business_task_id: 'alg_task_1', result_id: 'alg_result_demoabc', status: 'SUCCEEDED', warnings: [], artifacts: [] }],
  task_ids: ['alg_task_1'], result_ids: ['alg_result_demoabc'], warnings: [], blocked_reasons: [], answer: '完成', safety_status: 'safe',
}
const demoResult = {
  result_id: 'alg_result_demoabc', task_id: 'alg_task_1', algorithm_key: 'rgb_fertilization', status: 'SUCCEEDED', created_at: '', warnings: [],
  summary: { dose_control_mode: 'USER_RANGE', min_rate_kg_per_mu: 8, mean_rate_kg_per_mu: 8.94823029385783, max_rate_kg_per_mu: 10 },
  files: [{ file_id: 'file_1', file_type: 'dji', file_name: 'machine.zip', size_bytes: 1, checksum: null, created_at: '', proxy_download_url: '/api/files/file_1', availability: 'available', status: 'ready' }],
}

test('1 Assistant routes activate the redesigned AssistantPage', () => {
  assert.match(routes, /default: \(\) => import\('@\/presentation\/pages\/assistant\/AssistantPage\.vue'\)/)
  assert.match(routes, /path: '\/assistant'[\s\S]*components: assistantComponents/)
  assert.match(routes, /path: '\/assistant\/c\/:conversationId'[\s\S]*components: assistantComponents/)
})

test('2 new conversation creates a real scoped blank thread', () => {
  const store = conversationModule.useConversationStore()
  store.setScope({ userId: 'user_1', orgId: 'org_1' }, new MemoryStorage())
  const id = store.createNewConversation(() => ({ id: 'conversation_1', title: '新对话', createdAt: '', updatedAt: '', messages: [] }))
  assert.equal(id, 'conversation_1')
  assert.deepEqual(store.messages, [])
})

test('3 new conversation preserves authorized Farm Field Season context', () => {
  const context = contextModule.useContextStore()
  context.setOwnerScope({ userId: 'user_1', orgId: 'org_1' }, new MemoryStorage())
  context.applyAuthorizedWorkspace(context.beginHydration(), workspaceCatalog, { farmId: 'farm_1', fieldId: 'field_1', seasonId: 'season_1' })
  const before = { ...context.selection }
  const conversations = conversationModule.useConversationStore()
  conversations.setScope({ userId: 'user_1', orgId: 'org_1' }, new MemoryStorage())
  conversations.createNewConversation(() => ({ id: 'conversation_1', title: '新对话', createdAt: '', updatedAt: '', messages: [] }))
  assert.deepEqual(context.selection, before)
})

test('4 messages remain isolated between conversation threads', () => {
  const store = conversationModule.useConversationStore()
  store.setScope({ userId: 'user_1', orgId: 'org_1' }, new MemoryStorage())
  store.sessions = [
    { id: 'a', title: 'A', createdAt: '', updatedAt: '', messages: [] },
    { id: 'b', title: 'B', createdAt: '', updatedAt: '', messages: [] },
  ]
  store.appendMessage('a', { id: 'm1', role: 'user', content: 'A only', createdAt: '' })
  assert.equal(store.sessions.find(item => item.id === 'a').messages.length, 1)
  assert.equal(store.sessions.find(item => item.id === 'b').messages.length, 0)
})

test('5 conversation persistence keys are scoped by user and org', () => {
  const storage = new MemoryStorage()
  const store = conversationModule.useConversationStore()
  store.setScope({ userId: 'user_1', orgId: 'org_1' }, storage)
  store.createNewConversation(() => ({ id: 'scoped', title: 'Scoped', createdAt: '', updatedAt: '', messages: [] }))
  assert.ok([...storage.values.keys()].some(key => key.includes('user_1:org_1')))
  store.setScope({ userId: 'user_2', orgId: 'org_1' }, storage)
  assert.equal(store.sessions.length, 0)
})

test('6 refresh restore reloads only the scoped active conversation', () => {
  const storage = new MemoryStorage()
  let store = conversationModule.useConversationStore()
  store.setScope({ userId: 'user_1', orgId: 'org_1' }, storage)
  store.createNewConversation(() => ({ id: 'restored', title: '恢复', createdAt: '', updatedAt: '', messages: [] }))
  setActivePinia(createPinia())
  store = conversationModule.useConversationStore()
  store.setScope({ userId: 'user_1', orgId: 'org_1' }, storage)
  assert.equal(store.activeConversationId, 'restored')
})

test('7 route sync contains route-driven selection without reciprocal navigation', async () => {
  const source = await read('src/presentation/composables/useRouteStateSync.ts')
  assert.match(source, /selectConversationFromRoute/)
  assert.match(source, /routeName === ROUTE_NAMES\.assistant[\s\S]*clearActiveSelection/)
})

test('8 general consultation stays available without field context', () => {
  assert.match(page, /useAssistantConversation\(\)/)
  assert.match(homeComponent, /通用咨询可直接开始/)
})

test('9 field consultation sends authorized Farm Field Season context', async () => {
  const source = await read('src/presentation/composables/useAssistantConversation.ts')
  assert.match(source, /contextMode: hasFarm \? 'farm' : 'general'/)
  assert.match(source, /fieldId: contextStore\.selection\.fieldId/)
})

test('10 page-aware evidence exposes trusted pages', () => {
  const mapped = evidenceAdapter.mapEvidenceForUser({ source_title: '手册', citation_capability: 'PAGE_LEVEL', page_start: 8, page_end: 9 })
  assert.equal(mapped.capability, 'PAGE_LEVEL')
  assert.equal(mapped.trustedPageStart, 8)
})

test('11 legacy source-level evidence never invents a page', () => {
  const mapped = evidenceAdapter.mapEvidenceForUser({ source_title: '旧资料', citation_capability: 'SOURCE_LEVEL_ONLY', page_start: 88 })
  assert.equal(mapped.capability, 'SOURCE_LEVEL_ONLY')
  assert.equal(mapped.trustedPageStart, null)
})

test('12 Answer Safety maps blocking into user guidance and preserves technical detail', () => {
  const mapped = safetyAdapter.mapAnswerSafetyForUser({ compliant: false, blocked_actions: ['PRESCRIPTION'], answerSafetyStatus: 'sanitized', answerViolations: ['unsafe_dose'], missingFields: ['田块影像'] })
  assert.equal(mapped.needsNotice, true)
  assert.match(mapped.nextAction, /田块影像/)
  assert.ok(mapped.technicalItems.some(item => item.value === 'sanitized'))
})

test('13 ExecutionCard receives semantic working presentation', () => {
  const pending = executionAdapter.pendingAssistantExecution('生成追肥处方')
  assert.equal(pending.status, 'working')
  assert.equal(pending.stages[0].label, '正在准备')
})

test('14 USER_RANGE parses the Chinese wave dash in kg per mu', () => {
  assert.deepEqual(executionAdapter.parseUserRangeKgPerMu('按 8～10 kg/亩生成追肥处方。'), { min: 8, max: 10 })
})

test('15 USER_RANGE parses the en dash in kg per mu', () => {
  assert.deepEqual(executionAdapter.parseUserRangeKgPerMu('按 8–10 kg/亩生成追肥处方。'), { min: 8, max: 10 })
})

test('16 Task success alone does not resolve a readable Result', () => {
  assert.equal(resultAdapter.resolveAuthorizedAssistantResult([], { taskIds: ['alg_task_1'], resultIds: ['alg_result_demoabc'] }), null)
})

test('17 authorized matching Demo B result preserves 8 to 10 and mean value', () => {
  const mapped = resultAdapter.resolveAuthorizedAssistantResult([demoResult], { taskIds: ['alg_task_1'], resultIds: ['alg_result_demoabc'] })
  assert.equal(mapped.readable, true)
  assert.ok(mapped.metrics.some(item => item.value === '8.95 kg/亩'))
  assert.ok(mapped.metrics.some(item => item.value === '8–10 kg/亩'))
})

test('18 Demo C unresolved band mapping fails closed as needs attention', () => {
  const mapped = executionAdapter.mapAssistantExecution({ ...routeResponse, eligibility: [{ algorithm_key: 'multispectral_fertilization', eligible: false, reason_codes: ['BAND_MAPPING_UNRESOLVED'] }], execution_status: 'NOT_STARTED', execution_steps: [], task_ids: [], result_ids: [] })
  assert.equal(mapped.status, 'needs_attention')
  assert.equal(mapped.title, '这张多光谱影像暂时不能用于分析')
  assert.match(mapped.message, /无法可靠确认影像波段信息/)
})

test('19 default conversation presentation does not label provider runtime or IDs', () => {
  const template = messageComponent.split('<script')[0]
  assert.doesNotMatch(template, /provider|runtime|Task ID|Result ID|Artifact ID|result_ingested/i)
})

test('20 normal Assistant presentation does not expose technical detail or reasoning controls', () => {
  assert.doesNotMatch(page, /Task ID|Result ID|高级详情/)
  assert.doesNotMatch(messageComponent.split('<script')[0], /thinkingSteps|Lifecycle/)
})

test('21 existing authorized Result remains readable and opens only through an authorized stable route', () => {
  const mapped = resultAdapter.mapWorkspaceResultForAssistant(demoResult)
  assert.equal(mapped.readable, true)
  assert.match(page, /workspaceStore\.existingResults\.some[\s\S]*ROUTE_NAMES\.resultDetail/)
})

test('22 production Assistant source contains no mock or fake trigger', () => {
  assert.doesNotMatch(allNewAssistantSource, /mock answer|fake result|fake task|fake evidence|fake runtime|hardcoded demo/i)
})

test('23 production Assistant source contains no concrete local path or secret', () => {
  assert.doesNotMatch(allNewAssistantSource, /(?:E|C):\\|\/Users\/|password\s*=|session[_ -]?secret/i)
})

test('24 conversation and execution composables guard late response writes', async () => {
  const conversationSource = await read('src/presentation/composables/useAssistantConversation.ts')
  const executionSource = await read('src/presentation/composables/useAssistantExecution.ts')
  assert.match(conversationSource, /requestEpoch[\s\S]*isCurrent/)
  assert.match(conversationSource, /AbortController/)
  assert.match(executionSource, /requestEpoch === epoch[\s\S]*capturedScope === scopeKey/)
})

test('25 mobile and tablet layouts avoid a fixed desktop conversation sidebar', () => {
  assert.doesNotMatch(page, /assistant-page__desktop-sidebar/)
  assert.match(page, /AppDrawer[\s\S]*ConversationSidebar/)
  assert.match(page, /AppDrawer :open="compactOpen"[\s\S]*AssistantContextPanel/)
  assert.doesNotMatch(allNewAssistantSource, /min-width:\s*900px/)
})

test('shared conversation service safely falls back after a permitted stream failure', async () => {
  const expected = { answerResult: { answer: 'safe' }, evidenceList: [] }
  let fallback = 0
  const actual = await conversationService.runRuleAwareConversation(
    { query: 'question' },
    { onStreamFallback: () => { fallback += 1 } },
    { stream: async () => { throw new ruleAwareApi.RuleAwareStreamError('network', true) }, request: async () => expected },
  )
  assert.equal(actual, expected)
  assert.equal(fallback, 1)
})

test('authenticated stream preserves an authorized local workspace id and completes delta final done', async () => {
  const originalFetch = globalThis.fetch
  let requestBody
  const seen = { delta: '', final: 0, done: 0 }
  globalThis.fetch = async (_url, init) => {
    requestBody = JSON.parse(init.body)
    const final = {
      type: 'final', request_id: 'request_1', answer: '你好，我可以帮助你。', evidence: [],
      matched_rules: [], risk_tags: [], warnings: [], blocked_actions: [], suggestions: [],
      model: 'test-provider', tokens_used: 4, llm_status: 'configured',
    }
    const body = [
      'event: delta\ndata: {"type":"delta","text":"你好，我可以帮助你。"}\n\n',
      `event: final\ndata: ${JSON.stringify(final)}\n\n`,
      'event: done\ndata: {"type":"done"}\n\n',
    ].join('')
    return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream; charset=utf-8' } })
  }
  try {
    const result = await ruleAwareApi.streamRuleAwareAnswer(
      { query: '你好', contextMode: 'farm', contextFocus: 'farm_overview', farmId: 'farm_local_demo' },
      {
        onDelta: text => { seen.delta += text },
        onFinal: () => { seen.final += 1 },
        onDone: () => { seen.done += 1 },
      },
    )
    assert.equal(requestBody.context_mode, 'farm')
    assert.equal(requestBody.farm_id, 'farm_local_demo')
    assert.equal(seen.delta, '你好，我可以帮助你。')
    assert.equal(seen.final, 1)
    assert.equal(seen.done, 1)
    assert.equal(result.answerResult.answer, '你好，我可以帮助你。')
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('stream error event remains fail-closed and exposes its sanitized status', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => new Response(
    'event: error\ndata: {"type":"error","message":"请求无法完成，请稍后重试。","status_code":400}\n\n'
      + 'event: done\ndata: {"type":"done"}\n\n',
    { status: 200, headers: { 'Content-Type': 'text/event-stream; charset=utf-8' } },
  )
  try {
    await assert.rejects(
      ruleAwareApi.streamRuleAwareAnswer({ query: '你好' }, {}),
      error => error instanceof ruleAwareApi.RuleAwareStreamError
        && error.status === 400
        && error.fallbackAllowed === false,
    )
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('shared execution service preserves query and does not route ambiguous asset selection', async () => {
  let calls = 0
  const blocked = await executionService.executeAssistantIntent({ query: '按 8–10 kg/亩生成', farmId: 'f', fieldId: 'd', seasonId: 's', assetIds: ['1', '2', '3', '4', '5'] }, { route: async () => { calls += 1; return routeResponse } })
  assert.equal(blocked.kind, 'asset_selection_required')
  assert.equal(calls, 0)
  const routed = await executionService.executeAssistantIntent({ query: '按 8–10 kg/亩生成', farmId: 'f', fieldId: 'd', seasonId: 's', assetIds: ['1'] }, { route: async payload => { calls += 1; assert.equal(payload.user_query, '按 8–10 kg/亩生成'); return routeResponse } })
  assert.equal(routed.kind, 'routed')
  assert.equal(calls, 1)
})
