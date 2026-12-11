import { assertFrozenColors } from './helpers/final-product-style.mjs'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const read = path => readFile(path, 'utf8')
const routes = await read('src/router/routes.ts')
const shell = await read('src/presentation/layouts/AppShell.vue')
const page = await read('src/presentation/pages/assistant/AssistantPage.vue')
const home = await read('src/presentation/components/assistant/WorkbenchHome.vue')
const context = await read('src/presentation/components/assistant/AssistantContextPanel.vue')
const composer = await read('src/presentation/components/assistant/AssistantComposer.vue')
const thread = await read('src/presentation/components/assistant/ConversationThread.vue')
const message = await read('src/presentation/components/assistant/ConversationMessage.vue')
const plan = await read('src/presentation/components/assistant/AgentActionPlan.vue')
const execution = await read('src/presentation/components/assistant/ExecutionCard.vue')
const resultCard = await read('src/presentation/components/assistant/AssistantResultCard.vue')
const drawer = await read('src/design/components/AppDrawer.vue')
const tabs = await read('src/design/components/AppTabs.vue')
const assistantSource = [page, home, context, composer, thread, message, plan, execution, resultCard].join('\n')

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const resultAdapter = await vite.ssrLoadModule('/src/adapters/assistantResult.ts')
const taskAdapter = await vite.ssrLoadModule('/src/adapters/taskStatus.ts')
const evidenceAdapter = await vite.ssrLoadModule('/src/adapters/evidence.ts')

test('1 /assistant remains the canonical empty Workbench Home route', () => {
  assert.match(routes, /path: '\/'[\s\S]*redirect: \{ name: ROUTE_NAMES\.assistant \}/)
  assert.match(page, /v-if="isHome"[\s\S]*WorkbenchHome/)
})

test('2 Home leads with the frozen action-first question', () => assert.match(home, /今天想完成什么生产任务？/))

test('3 Home exposes exactly three context-aware quick goals per state', () => {
  assert.match(home, /if \(props\.results\.length\)/)
  assert.match(home, /if \(!props\.contextComplete\)/)
  assert.equal((home.match(/label: '/g) || []).length, 9)
})

test('4 quick goals only prefill a natural-language prompt', () => {
  assert.match(home, /@click="emit\('prompt', goal\.prompt\)"/)
  assert.doesNotMatch(home, /executeForMessage|routeWorkspaceAgentTask|createAgentAlgorithmTask/)
})

test('5 Home is not a KPI dashboard', () => assert.doesNotMatch(home, /服务健康|算法数量|文献数量|数据库条数|系统运行统计|KPI/i))

test('6 empty Home reuses the existing conversation composer contract', () => {
  assert.match(page, /AssistantComposer ref="composer" variant="home"/)
  assert.match(page, /conversation\.sendQuestion\(payload\.query/)
})

test('7 mobile does not autofocus while desktop can', () => assert.match(page, /matchMedia\('\(min-width: 768px\)'\)[\s\S]*composer\.value\?\.focus/))

test('8 permanent conversation second column is removed', () => {
  assert.doesNotMatch(page, /desktop-sidebar|flex:\s*0 0 264px/)
  assert.match(page, /AppDrawer[\s\S]*ConversationSidebar/)
})

test('9 history drawer has focus trap escape and restore-focus support', () => {
  assert.match(page, /initial-focus-selector="\.conversation-sidebar__new"/)
  assert.match(drawer, /useOverlayFocus/)
  assert.match(drawer, /onEscape/)
})

test('10 Assistant routes supply a named persistent context panel', () => {
  assert.match(routes, /contextPanel: 'persistent'/)
  assert.match(routes, /context: \(\) => import\('@\/presentation\/components\/assistant\/AssistantContextPanel\.vue'\)/)
  assert.match(shell, /RouterView name="context"/)
})

test('11 Context Panel information model is Context Data Activity Output', () => {
  for (const label of ['上下文', '数据', '活动', '输出']) assert.match(context, new RegExp(`label: '${label}'`))
})

test('12 empty optional context tabs are hidden', () => {
  assert.match(context, /workspaceStore\.assets\.length \|\| workspaceStore\.error/)
  assert.match(context, /actionPlan\.value\.visible \|\| latestExecution\.value \|\| recentTask\.value/)
  assert.match(context, /latestResult\.value \|\| evidenceCount\.value/)
})

test('13 context selection uses the existing authorized stores without guessing', () => {
  assert.match(context, /contextStore\.authorizedFarms/)
  assert.match(context, /contextStore\.authorizedFields/)
  assert.match(context, /contextStore\.authorizedSeasons/)
  assert.match(context, /未选择，不会自动猜测/)
  assert.match(context, /workspaceStore\.changeFarm/)
})

test('14 normal Context presentation exposes names and no raw entity IDs', () => {
  const template = context.split('<script')[0]
  assert.doesNotMatch(template, /farm_id|field_id|season_id|asset_id|result_id|task_id/i)
})

test('15 unresolved multispectral bands remain explicit and fail closed', () => {
  assert.match(context, /BAND_MAPPING_UNRESOLVED/)
  assert.match(context, /不会根据文件名或影像内容猜测波段/)
})

test('16 Agent plan and execution are capped at five semantic steps', () => {
  assert.match(plan, /plan\.steps\.slice\(0, 5\)/)
  assert.match(execution, /execution\.stages\.slice\(0, 5\)/)
})

test('17 normal Agent presentation contains no chain of thought or internal routing vocabulary', () => {
  const normal = `${plan.split('<script')[0]}\n${execution.split('<script')[0]}`
  assert.doesNotMatch(normal, /chain.of.thought|思维链|tool_key|provider|registry|route decision|raw orchestration/i)
})

test('18 Task success remains execution completion rather than Result readability', () => {
  assert.equal(taskAdapter.mapTaskStatus('SUCCEEDED').executionComplete, true)
  assert.equal(resultAdapter.resolveAuthorizedAssistantResult([], { taskIds: ['task_1'], resultIds: ['result_1'] }), null)
  assert.match(context, /成果是否可读仍以真实匹配结果为准/)
})

test('19 embedded result stays a readable-only summary card', () => {
  assert.match(resultCard, /v-if="result\.readable"/)
  assert.match(resultCard, /result\.metrics\.slice\(0, 3\)/)
  assert.match(resultCard, /打开完整结果/)
  assert.doesNotMatch(resultCard.split('<script')[0], /地图|全部文件|高级详情|下载机器文件|raw ID/i)
})

test('20 full Result CTA is canonical and authorization-checked', () => assert.match(page, /workspaceStore\.existingResults\.some[\s\S]*ROUTE_NAMES\.resultDetail/))

test('21 source-level evidence never receives a fabricated page', () => {
  const mapped = evidenceAdapter.mapEvidenceForUser({ source_title: '来源', citation_capability: 'SOURCE_LEVEL_ONLY', page_start: 9 })
  assert.equal(mapped.capability, 'SOURCE_LEVEL_ONLY')
  assert.equal(mapped.trustedPageStart, null)
  assert.match(context, /PAGE_LEVEL[\s\S]*SOURCE_LEVEL_ONLY/)
})

test('22 main answer reading width and message spacing use R0 semantic tokens', () => {
  assert.match(message, /max-width: var\(--v2-assistant-reading\)/)
  assert.match(thread, /gap: var\(--v2-space-6\)/)
})

test('23 responsive context uses the frozen 288–304 rail only from 1600 and a drawer below it', () => {
  assert.match(shell, /v2-context-panel-large/)
  assert.match(shell, /CONTEXT_RAIL_MIN_WIDTH = 1600/)
  assert.match(page, /AppDrawer :open="compactOpen"/)
})

test('24 tabs provide keyboard and ARIA semantics', () => {
  assert.match(tabs, /role="tablist"/)
  assert.match(tabs, /role="tab"/)
  assert.match(tabs, /aria-controls/)
  assert.match(tabs, /ArrowRight[\s\S]*ArrowLeft[\s\S]*Home[\s\S]*End/)
  assert.match(context, /role="tabpanel"/)
})

test('25 normal Assistant source adds no unreviewed production colors or nested cards', () => {
  assertFrozenColors(assistantSource, ['src/presentation/pages/assistant/AssistantPage.vue', ...['WorkbenchHome','AssistantContextPanel','AssistantComposer','ConversationThread','ConversationMessage','AgentActionPlan','ExecutionCard','AssistantResultCard'].map(name => `src/presentation/components/assistant/${name}.vue`)])
  assert.doesNotMatch(assistantSource, /<AppCard[\s\S]{0,800}<AppCard/)
})
