import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const read = path => readFile(path, 'utf8')
const [tokens, sidebar, shell, routes, home, page, composer, contextBar, contextPanel, thread, message, result, evidencePreview, plan, execution, fixture, harnessConfig] = await Promise.all([
  read('src/design/tokens.css'),
  read('src/presentation/navigation/GlobalSidebar.vue'),
  read('src/presentation/layouts/AppShell.vue'),
  read('src/router/routes.ts'),
  read('src/presentation/components/assistant/WorkbenchHome.vue'),
  read('src/presentation/pages/assistant/AssistantPage.vue'),
  read('src/presentation/components/assistant/AssistantComposer.vue'),
  read('src/presentation/components/assistant/AssistantContextBar.vue'),
  read('src/presentation/components/assistant/AssistantContextPanel.vue'),
  read('src/presentation/components/assistant/ConversationThread.vue'),
  read('src/presentation/components/assistant/ConversationMessage.vue'),
  read('src/presentation/components/assistant/AssistantResultCard.vue'),
  read('src/presentation/components/assistant/AssistantEvidencePreview.vue'),
  read('src/presentation/components/assistant/AgentActionPlan.vue'),
  read('src/presentation/components/assistant/ExecutionCard.vue'),
  read('tests/fixtures/final-ui-visual-fixture-harness.ts'),
  read('tests/fixtures/vite-final-ui-visual.config.mjs'),
])

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const navigation = await vite.ssrLoadModule('/src/presentation/navigation/navigationModel.ts')

async function productionSource() {
  const values = []
  async function walk(path) {
    for (const entry of await readdir(path, { withFileTypes: true })) {
      const current = `${path}/${entry.name}`
      if (entry.isDirectory()) await walk(current)
      else values.push(await read(current))
    }
  }
  await walk('src')
  return values.join('\n')
}

test('1 ordinary primary navigation is exactly the R0 four-item model', () => {
  assert.deepEqual(navigation.VISIBLE_PRIMARY_NAVIGATION.map(item => item.label), ['智能助手', '我的农田', '任务与成果', '专业工具'])
  assert.equal(navigation.VISIBLE_PRIMARY_NAVIGATION.length, 4)
  assert.match(routes, /path: '\/knowledge'/)
})

test('2 unified sidebar inherits conversation creation search history and scoped store authority', () => {
  for (const value of ['新建对话', '搜索对话', '最近对话', '今天', '昨天', '更早']) assert.match(sidebar, new RegExp(value))
  assert.match(sidebar, /useConversationStore/)
  assert.match(sidebar, /conversationStore\.createNewConversation\(\)/)
  assert.match(sidebar, /conversationStore\.selectConversation\(id\)/)
  assert.doesNotMatch(sidebar, /localStorage|rice_agent_chat_sessions/)
})

test('3 R0 geometry preserves 272 236 820 and 760 authorities', () => {
  for (const rule of [
    /--v2-navigation-expanded: 272px/,
    /--v2-navigation-compact: clamp\(236px, 18\.9vw, 272px\)/,
    /--v2-assistant-reading: 820px/,
    /--v2-assistant-composer: 760px/,
  ]) assert.match(tokens, rule)
  assert.match(message, /v2-assistant-reading/)
  assert.match(composer, /v2-assistant-composer/)
  assert.match(composer, /min-height: 56px/)
})

test('4 Assistant home is agent-first and uses three suggestions per context state', () => {
  assert.match(home, /workbench-home__ai-mark/)
  assert.match(home, /今天想完成什么生产任务？/)
  assert.equal((home.match(/label: '/g) || []).length, 9)
  assert.match(home, /!props\.contextComplete/)
  assert.match(home, /props\.results\.length/)
  assert.doesNotMatch(home, /最近活动|最近数据|需要处理|KPI|dashboard/i)
})

test('5 compact context defaults to Field Season and at most three user statuses', () => {
  const scope = contextPanel.match(/<dl class="scope-list">([\s\S]*?)<\/dl>/)?.[1] || ''
  assert.match(scope, /田块/)
  assert.match(scope, /生产季/)
  assert.doesNotMatch(scope, /农场/)
  assert.match(contextBar, /return items\.slice\(0, 3\)/)
  for (const value of ['RGB 可用', '已有成果', 'M3M 待确认']) assert.match(`${contextBar}\n${contextPanel}`, new RegExp(value))
})

test('6 conversation retains semantic action plan execution result and evidence entities', () => {
  assert.match(message, /AgentActionPlan/)
  assert.match(message, /ExecutionCard/)
  assert.match(message, /AssistantResultCard/)
  assert.match(message, /AssistantEvidencePreview/)
  assert.match(result, /v-if="result\.readable"/)
  assert.match(result, /打开完整结果/)
  assert.match(evidencePreview, /mapEvidenceForUser/)
  assert.match(evidencePreview, /PAGE_LEVEL/)
  assert.match(evidencePreview, /SOURCE_LEVEL_ONLY/)
})

test('7 action plan and execution expose user semantics without internal routing vocabulary', () => {
  const presentation = `${plan.split('<script')[0]}\n${execution.split('<script')[0]}`
  assert.doesNotMatch(presentation, /tool_key|reason_code|provider|registry|raw ID|chain.of.thought/i)
  for (const value of ['检查当前田块', '查看已有成果', '检查可用数据', '判断专业分析', '执行']) assert.match(fixture, new RegExp(value))
  assert.match(fixture, /正在生成追肥处方/)
})

test('8 M3M visual state stays fail closed with no result or dose', () => {
  const block = fixture.slice(fixture.indexOf("id: 'visual-m3m-fail-closed-001'"))
  assert.match(block, /不会执行分析/)
  assert.match(block, /不会创建任务、成果或施肥剂量/)
  assert.match(block, /status: 'needs_attention'/)
  assert.doesNotMatch(block, /assistantResult:/)
})

test('9 responsive composition keeps the 1024 rail and switches to compact navigation at 768', () => {
  assert.match(sidebar, /min-width: 769px[\s\S]*max-width: 1439px/)
  assert.match(sidebar, /max-width: 768px[\s\S]*repeat\(4/)
  assert.match(shell, /CONTEXT_RAIL_MIN_WIDTH = 1600/)
  assert.match(page, /AppDrawer[\s\S]*ConversationSidebar/)
  assert.match(composer, /position: sticky/)
  assert.match(thread, /conversation-message:first-child[\s\S]*margin-top: auto/)
})

test('10 authenticated visual harness stays test only and out of production bundles', async () => {
  assert.match(fixture, /TEST ONLY/)
  assert.match(harnessConfig, /127\.0\.0\.1:58211/)
  assert.equal((await productionSource()).includes('p6_5-visual'), false)
  assert.doesNotMatch(fixture, /Bearer\s+|sk-[A-Za-z0-9_-]+|document\.cookie|auth.*bypass/i)
})
