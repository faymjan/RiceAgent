/** TEST ONLY. This entry is excluded from every production build. */
import { createApp, nextTick, watch } from 'vue'
import App from '../../src/App.vue'
import router from '../../src/router'
import { pinia } from '../../src/stores'
import { useAuthStore } from '../../src/stores/auth'
import '../../src/design/tokens.css'
import '../../src/styles/global.css'

const initialFixtureParams = new URLSearchParams(window.location.search)
const visualFixtureState = initialFixtureParams.get('fixtureState') || ''
const nativeFetch = window.fetch.bind(window)
window.fetch = (input, init = {}) => nativeFetch(input, {
  ...init,
  headers: { ...(init.headers || {}), 'x-rice-visual-state': visualFixtureState },
})

const scope = 'visual_fixture_user:visual_fixture_org'
const conversationId = 'visual-conversation-001'
const now = '2026-08-21T08:30:00.000Z'
const sessions = [{
  id: conversationId,
  title: '东区一号田追肥判断与可信依据',
  createdAt: now,
  updatedAt: now,
  messages: [
    { id: 'visual-user-001', role: 'user', content: '请结合东区一号田当前 RGB 影像，判断是否需要追肥，并说明证据边界。', createdAt: '16:28' },
    {
      id: 'visual-assistant-001', role: 'assistant', mode: 'topdressing', createdAt: '16:30', generationStatus: 'done',
      content: '当前授权结果显示田块存在分级追肥需求。平均施用量为 **44.96 kg 商品肥/亩**，执行范围为 43.39–46.53 kg 商品肥/亩。\n\n该结论来自已登记的 RGB 处方结果；地图颜色仅用于区分类别，具体剂量以图例文字和结果文件为准。',
      evidenceList: [
        { source_title: '水稻氮肥管理技术规范', topic_name: '追肥决策', section_path: '第 4 章 / 田间诊断', score: 0.91, content: '追肥决策应结合苗情、目标产量与田间监测结果综合判断。', page_start: 18, page_end: 18, citation_capability: 'PAGE_LEVEL' },
        { source_title: '组织知识库：水稻生产手册（长标题视觉压力测试版本）', topic_name: '氮肥管理', section_path: '分蘖期管理', score: 0.77, content: '资料仅提供来源级定位，未返回可信页码。', citation_capability: 'SOURCE_LEVEL_ONLY' },
      ],
      assistantResult: {
        resultId: 'alg_result_rgb001', taskId: 'alg_task_rgb001', title: 'RGB 追肥处方', readable: true,
        summary: '处方已完成登记，可查看空间分布、可信图例和受控成果文件。',
        metrics: [{ label: '平均施用量', value: '44.96 kg 商品肥/亩', emphasis: true }, { label: '执行范围', value: '43.39–46.53 kg 商品肥/亩' }],
        artifacts: [{ id: 'rgb_display_cog_ed1870c189111699', name: 'RGB 追肥处方 COG', downloadable: true, downloadUrl: '/api/algorithms/tasks/alg_task_rgb001/result/files/rgb_display_cog_ed1870c189111699/download' }],
        technicalItems: [{ label: 'Result status', value: 'SUCCEEDED' }],
      },
      answerResult: { answer: '', suggestions: ['查看完整 RGB 处方', '解释图例与剂量'], warnings: [], risk_tags: [], matched_rules: [], blocked_actions: [], compliant: true, model: 'visual-fixture', topic_summary: '追肥', answerBoundary: { context_mode: 'farm', used_farm_context: true, has_trusted_result: true, trusted_result_id: 'alg_result_rgb001', algorithm_task_id: 'alg_task_rgb001', numeric_result_allowed: true, review_required: false, boundary_summary: '仅使用已授权结果。', user_action_hint: '查看完整结果。' } },
    },
  ],
}, {
  id: 'visual-action-plan-001',
  title: '东区一号田长势检查与追肥行动计划',
  createdAt: '2026-08-21T08:32:00.000Z',
  updatedAt: '2026-08-21T08:32:00.000Z',
  messages: [
    { id: 'visual-plan-user-001', role: 'user', content: '请检查东区一号田当前长势和可用数据，再判断是否需要生成追肥处方。', createdAt: '16:32' },
    {
      id: 'visual-plan-assistant-001', role: 'assistant', mode: 'topdressing', createdAt: '16:33', generationStatus: 'done',
      content: '我会先确认当前田块和生产季，再检查已有成果与可用影像；只有条件满足时才会进入专业分析。',
      answerResult: {
        answer: '', suggestions: [], warnings: [], risk_tags: [], matched_rules: [], blocked_actions: [], compliant: true, model: 'visual-fixture', topic_summary: '追肥行动计划',
        agentPlan: {
          intent: 'algorithm_request', confidence: 0.94, used_context: ['farm', 'field', 'season'], missing_inputs: [], recommended_next_actions: [], should_ask_clarifying_question: false, answer_strategy: 'test-only-visual-plan', risk_notes: [],
          action_plan: {
            plan_required: true, plan_type: 'field_analysis', runtime_status: 'LIVE_EXISTING_SUPPORT',
            steps: [
              { step_key: 'check_context', user_label: '检查当前田块', status: 'complete' },
              { step_key: 'check_result', user_label: '查看已有成果', status: 'complete' },
              { step_key: 'check_data', user_label: '检查可用数据', status: 'working' },
              { step_key: 'judge_analysis', user_label: '判断专业分析', status: 'pending' },
              { step_key: 'execute', user_label: '执行', status: 'pending' },
            ],
          },
        },
      },
      assistantExecution: {
        status: 'working', title: '正在生成追肥处方', message: '正在使用已确认的田块范围和 RGB 数据；已有成果仍会保留。',
        stages: [{ id: 'context', label: '检查当前田块', status: 'complete' }, { id: 'data', label: '检查可用数据', status: 'working' }, { id: 'prescription', label: '生成追肥处方', status: 'working' }],
        requestedRangeKgPerMu: null, canRetry: false, technicalItems: [], technicalDetail: {},
      },
    },
  ],
}, {
  id: 'visual-m3m-fail-closed-001',
  title: 'M3M 多光谱波段确认',
  createdAt: '2026-08-21T08:34:00.000Z',
  updatedAt: '2026-08-21T08:34:00.000Z',
  messages: [
    { id: 'visual-m3m-user-001', role: 'user', content: '请直接使用 M3M 多光谱影像生成追肥处方。', createdAt: '16:34' },
    {
      id: 'visual-m3m-assistant-001', role: 'assistant', mode: 'topdressing', createdAt: '16:35', generationStatus: 'done',
      content: '当前多光谱数据的波段映射尚未确认。系统不会根据文件名或影像内容猜测波段，因此不会执行分析，也不会创建任务、成果或施肥剂量。',
      answerResult: { answer: '', suggestions: ['打开当前数据查看待确认项'], warnings: ['波段信息待确认'], risk_tags: [], matched_rules: [], blocked_actions: [], compliant: true, model: 'visual-fixture', topic_summary: 'M3M 波段确认' },
      assistantExecution: {
        status: 'needs_attention', title: '波段信息待确认', message: '条件未满足，本次不会执行；请先确认真实波段映射。',
        stages: [{ id: 'context', label: '检查当前田块', status: 'complete' }, { id: 'data', label: '检查可用数据', status: 'needs_attention', detail: 'M3M 波段尚未确认' }],
        requestedRangeKgPerMu: null, canRetry: false, technicalItems: [], technicalDetail: {},
        dataReadiness: [{ label: '多光谱数据', value: '波段信息待确认' }],
      },
    },
  ],
}, {
  id: 'visual-tool-choice-001',
  title: '选择追肥分析方式',
  createdAt: '2026-08-21T08:36:00.000Z',
  updatedAt: '2026-08-21T08:36:00.000Z',
  messages: [
    { id: 'visual-choice-user-001', role: 'user', content: '请分析当前田块是否需要追肥。', createdAt: '16:36' },
    { id: 'visual-choice-assistant-001', role: 'assistant', mode: 'topdressing', createdAt: '16:37', generationStatus: 'done', content: '当前有两种已确认的数据来源可以继续分析。请选择一种方式后，系统会再次核对当前条件。', assistantExecution: {
      status: 'needs_attention', title: '请选择一种分析方式', message: '当前有多种可用数据来源，系统不会自行判断哪一种更适合。',
      stages: [{ id: 'choice', label: '等待选择分析方式', status: 'needs_attention' }], requestedRangeKgPerMu: null, canRetry: false, technicalItems: [], technicalDetail: {},
      toolSelection: { title: '请选择分析方式', message: '请选择要使用的真实数据来源。', explicitChoice: false, ambiguousCandidates: true, choices: [
        { toolKey: 'rgb_fertilization', label: 'RGB 无人机影像', dataLabel: '8 月 18 日采集 · 可用', available: true },
        { toolKey: 'satellite_fertilization', label: '卫星影像', dataLabel: '8 月 15 日采集 · 可用', available: true },
      ] },
    } },
  ],
}, {
  id: 'visual-source-evidence-001',
  title: '来源级资料说明',
  createdAt: '2026-08-21T08:38:00.000Z',
  updatedAt: '2026-08-21T08:38:00.000Z',
  messages: [
    { id: 'visual-source-user-001', role: 'user', content: '请说明这条建议的资料来源。', createdAt: '16:38' },
    { id: 'visual-source-assistant-001', role: 'assistant', createdAt: '16:39', generationStatus: 'done', content: '这条说明只返回了来源级资料，没有可信页码，因此不会显示页码或片段定位。', evidenceList: [
      { source_title: '水稻生产管理资料', topic_name: '田间管理', content: '该资料只可确认来源，不提供可信页码。', citation_capability: 'SOURCE_LEVEL_ONLY' },
    ] },
  ],
}, {
  id: 'visual-error-001',
  title: '回答暂未完成',
  createdAt: '2026-08-21T08:40:00.000Z',
  updatedAt: '2026-08-21T08:40:00.000Z',
  messages: [
    { id: 'visual-error-user-001', role: 'user', content: '请读取当前田块数据。', createdAt: '16:40' },
    { id: 'visual-error-assistant-001', role: 'assistant', createdAt: '16:41', generationStatus: 'error', content: '', error: '当前数据暂时无法读取。请稍后重试，或重新打开当前上下文。' },
  ],
}, {
  id: 'visual-long-conversation-001',
  title: '东区一号田长期生产跟进',
  createdAt: '2026-08-21T08:42:00.000Z',
  updatedAt: '2026-08-21T08:42:00.000Z',
  messages: [
    { id: 'visual-long-user-001', role: 'user', content: '请概括当前田块需要关注的情况。', createdAt: '16:42' },
    { id: 'visual-long-assistant-001', role: 'assistant', createdAt: '16:43', generationStatus: 'done', content: '当前可以先查看已有成果，并结合最近影像确认田间差异。以下建议只基于已经确认的田块、生产季和数据状态。' },
    { id: 'visual-long-user-002', role: 'user', content: '如果我要重新分析，需要注意什么？', createdAt: '16:44' },
    { id: 'visual-long-assistant-002', role: 'assistant', createdAt: '16:45', generationStatus: 'done', content: '重新分析会保留已有成果。开始前需要确认当前上下文和可用数据；如果有多种分析方式可以使用，系统会请你选择，不会静默替换。' },
    { id: 'visual-long-user-003', role: 'user', content: '请继续说明依据边界。', createdAt: '16:46' },
    { id: 'visual-long-assistant-003', role: 'assistant', createdAt: '16:47', generationStatus: 'done', content: '算法结果、AI 说明和资料依据会分别呈现。没有可信页码的资料只显示来源级信息，不会补造页码。', evidenceList: [
      { source_title: '水稻氮肥管理技术规范', content: '追肥决策需结合田间状态与监测结果。', page_start: 18, page_end: 18, citation_capability: 'PAGE_LEVEL' },
    ] },
  ],
}]

if (initialFixtureParams.get('home') === '1') sessions.unshift({
  id: 'visual-home-empty-001',
  title: '新对话',
  createdAt: now,
  updatedAt: now,
  messages: [],
})
localStorage.setItem(`rice_agent_chat_sessions_v2:${scope}`, JSON.stringify(sessions))
localStorage.setItem(`rice_agent_current_session_id_v2:${scope}`, initialFixtureParams.get('home') === '1' ? 'visual-home-empty-001' : conversationId)
localStorage.setItem(`rice_chat_project_folders_v2:${scope}`, '[]')
localStorage.setItem(`rice_chat_project_folder_assignments_v2:${scope}`, '{}')

const fixtureParams = initialFixtureParams
if (fixtureParams.get('expert') === '1') localStorage.setItem(`rice_agent_expert_mode_v2:${scope}`, 'enabled')
else localStorage.removeItem(`rice_agent_expert_mode_v2:${scope}`)
const requestedRoute = fixtureParams.get('route') || '/assistant'
document.documentElement.dataset.visualReviewStage = 'booting'
createApp(App).use(pinia).use(router).mount('#app')
await router.isReady()
await nextTick()
const authStore = useAuthStore()
if (authStore.authStatus !== 'authenticated') await new Promise<void>(resolve => {
  const stop = watch(() => authStore.authStatus, status => {
    if (status === 'authenticated') { stop(); resolve() }
  }, { immediate: true })
})
document.documentElement.dataset.visualReviewStage = 'opening-requested-route'
await router.replace(requestedRoute)
await nextTick()
const routeSelector = fixtureParams.get('fixtureState') === 'admin-unauthorized' ? '.access-denied'
  : requestedRoute.startsWith('/farms') ? '.farms-page__hierarchy'
  : requestedRoute.startsWith('/fields/') ? '.field-page__workspace'
    : requestedRoute.startsWith('/results/') ? '.result-detail-page__panel'
      : requestedRoute === '/results' ? '.result-list'
        : requestedRoute.startsWith('/tasks/') ? '.task' + '-detail-overview'
          : requestedRoute.startsWith('/knowledge') ? '.knowledge-page'
            : requestedRoute.startsWith('/admin') ? '#primary-workspace'
          : requestedRoute === '/assistant' ? '.assistant-page'
            : '#primary-workspace'
const target = await new Promise<HTMLElement>((resolve, reject) => {
  const current = document.querySelector<HTMLElement>(routeSelector)
  if (current) return resolve(current)
  const observer = new MutationObserver(() => {
    const candidate = document.querySelector<HTMLElement>(routeSelector)
    if (candidate) { observer.disconnect(); clearTimeout(timeout); resolve(candidate) }
  })
  const timeout = window.setTimeout(() => { observer.disconnect(); reject(new Error(`Visual target did not mount: ${routeSelector}`)) }, 15000)
  observer.observe(document.body, { childList: true, subtree: true })
})
target.dataset.visualReady = String(router.currentRoute.value.name || 'route-ready')
document.body.dataset.visualRoute = String(router.currentRoute.value.name || '')
document.body.dataset.visualState = 'ready'
document.documentElement.dataset.visualReviewReady = 'true'
document.documentElement.dataset.visualReviewStage = 'ready'
