import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())

const handoff = await vite.ssrLoadModule('/src/presentation/composables/useCrossModuleHandoff.ts')
const read = path => readFile(path, 'utf8')
const sources = Object.fromEntries(await Promise.all([
  'src/presentation/pages/fields/FieldDetailPage.vue',
  'src/presentation/components/fields/FieldData.vue',
  'src/presentation/pages/assistant/AssistantPage.vue',
  'src/presentation/components/assistant/EvidenceDrawer.vue',
  'src/presentation/pages/results/ResultDetailPage.vue',
  'src/presentation/components/evidence/EvidencePanel.vue',
  'src/presentation/pages/tasks/TaskDetailPage.vue',
  'src/presentation/pages/expert/ProfessionalToolPage.vue',
  'src/presentation/composables/useExpertTool.ts',
  'src/presentation/pages/knowledge/KnowledgePage.vue',
  'src/presentation/composables/useRouteStateSync.ts',
].map(async path => [path, await read(path)])))

const route = query => ({ query })
const template = source => source.split('<script')[0]

test('01 field result return restores the field Results tab without showing IDs in product copy', () => {
  assert.deepEqual(handoff.handoffReturnTarget(route({ origin: 'field', returnField: 'field_1', returnTab: 'results', season: 'season_1' })), { name: 'field-detail', params: { fieldId: 'field_1' }, query: { tab: 'results', season: 'season_1' } })
  assert.equal(handoff.handoffReturnLabel({ origin: 'field', returnTab: 'results' }), '返回田块成果')
})

test('02 Assistant handoff returns to the exact conversation when it is still safe', () => {
  assert.deepEqual(handoff.handoffReturnTarget(route({ origin: 'assistant', conversation: 'conversation_1' })), { name: 'assistant-conversation', params: { conversationId: 'conversation_1' } })
  assert.equal(handoff.handoffReturnTarget(route({ origin: 'assistant', conversation: '../bad' })).name, 'assistant')
})

test('03 Result to Knowledge retains the exact readable Result return target', () => {
  assert.deepEqual(handoff.handoffReturnTarget(route({ origin: 'result', returnResult: 'alg_result_1', returnResultTab: 'evidence' })), { name: 'result-detail', params: { resultId: 'alg_result_1' }, query: { tab: 'evidence' } })
})

test('04 Tool task/result returns preserve only the sanctioned tool context', () => {
  const target = handoff.handoffReturnTarget(route({ origin: 'tool', returnTool: 'rgb', farm: 'farm_1', field: 'field_1', season: 'season_1', asset: 'asset_1', dose: 'USER_RANGE', min: '4', max: '8' }))
  assert.deepEqual(target, { name: 'expert-rgb', query: { origin: 'tool-return', farm: 'farm_1', field: 'field_1', season: 'season_1', asset: 'asset_1', dose: 'USER_RANGE', min: '4', max: '8' } })
})

test('05 invalid origin and unsafe IDs fail safe without an invented return route', () => {
  assert.equal(handoff.handoffOrigin({ origin: 'router-state' }), 'direct')
  assert.equal(handoff.handoffReturnTarget(route({ origin: 'field', returnField: '../private' })), null)
  assert.equal(handoff.handoffId({ field: '<script>' }, 'field'), '')
})

test('06 Field can explicitly hand off a selected RGB or M3M asset to a tool', () => {
  assert.match(sources['src/presentation/components/fields/FieldData.vue'], /使用 RGB 追肥工具/)
  assert.match(sources['src/presentation/components/fields/FieldData.vue'], /查看多光谱追肥条件/)
  assert.match(sources['src/presentation/pages/fields/FieldDetailPage.vue'], /fieldHandoffQuery/)
})

test('07 selected M3M asset still enters the frozen fail-closed readiness path', () => {
  assert.match(sources['src/presentation/pages/expert/ProfessionalToolPage.vue'], /波段映射尚未确认，因此当前不能执行分析/)
  assert.match(sources['src/presentation/composables/useExpertTool.ts'], /assetOptions\.value\.some\(asset => asset\.id === assetId\)/)
  assert.doesNotMatch(sources['src/presentation/composables/useExpertTool.ts'], /force.?run|RGB fallback|自动猜测/i)
})

test('08 Assistant explicit choice opens the selected tool and never silently substitutes it', () => {
  const source = sources['src/presentation/pages/assistant/AssistantPage.vue']
  assert.match(source, /rgb_fertilization: ROUTE_NAMES\.expertRgb/)
  assert.match(source, /multispectral_fertilization: ROUTE_NAMES\.expertMultispectral/)
  assert.match(source, /router\.push\(\{ name: routeName, query:/)
})

test('09 Assistant existing Result and Task links preserve conversation origin', () => {
  const source = sources['src/presentation/pages/assistant/AssistantPage.vue']
  assert.match(source, /taskDetail, params: \{ taskId \}, query: assistantHandoffQuery/)
  assert.match(source, /resultDetail, params: \{ resultId \}, query: assistantHandoffQuery/)
})

test('10 Result Explain carries natural instruction through the draft and a return contract', () => {
  const source = sources['src/presentation/pages/results/ResultDetailPage.vue']
  assert.match(source, /conversation\.setDraft/)
  assert.match(source, /resultHandoffQuery\(result\.resultId, activeTab\.value\)/)
  assert.doesNotMatch(source, /resultId.*innerText|returnResult.*innerText/)
})

test('11 Result Evidence offers an actual Knowledge handoff rather than a fabricated citation', () => {
  assert.match(sources['src/presentation/components/evidence/EvidencePanel.vue'], /查找相关资料/)
  assert.match(sources['src/presentation/pages/results/ResultDetailPage.vue'], /@open-knowledge="openKnowledge"/)
})

test('12 Assistant Evidence offers the same origin-aware Knowledge handoff', () => {
  assert.match(sources['src/presentation/components/assistant/EvidenceDrawer.vue'], /@click="emit\('open-knowledge'\)"/)
  assert.match(sources['src/presentation/pages/assistant/AssistantPage.vue'], /function openKnowledge/)
})

test('13 Knowledge return resolves Assistant and Result origins while unknown origins remain direct', () => {
  const source = sources['src/presentation/pages/knowledge/KnowledgePage.vue']
  assert.match(source, /handoffReturnTarget/)
  assert.match(source, /origin\.value === 'evidence'/)
  assert.doesNotMatch(template(source), /origin=assistant|returnTo=|fieldId|resultId|taskId/)
})

test('14 Knowledge source selection is URL-restorable without leaking it into copy', () => {
  const source = sources['src/presentation/pages/knowledge/KnowledgePage.vue']
  assert.match(source, /query: \{ \.\.\.route\.query, source: item\.id \}/)
  assert.match(source, /handoffId\(route\.query, 'source'\)/)
})

test('15 Tool route restoration validates context against the authorized catalog before selecting it', () => {
  const source = sources['src/presentation/composables/useExpertTool.ts']
  assert.match(source, /await workspace\.refreshCatalog\(\)/)
  assert.match(source, /context\.selectFarm\(farmId\)/)
  assert.match(source, /context\.selectField\(fieldId\)/)
  assert.match(source, /context\.selectSeason\(seasonId\)/)
})

test('16 global context restoration is centralized and authorization-backed', () => {
  const source = sources['src/presentation/composables/useRouteStateSync.ts']
  assert.match(source, /async function restoreHandoffContext/)
  assert.match(source, /workspaceStore\.refreshCatalog\(\)/)
  assert.doesNotMatch(source, /localStorage.*route\.query|sessionStorage.*route\.query/)
})

test('17 Task to Result carries its tool origin so Task success remains distinct from Result readability', () => {
  const source = sources['src/presentation/pages/tasks/TaskDetailPage.vue']
  assert.match(source, /resultDetail, params: \{ resultId \}, query: route\.query/)
  assert.match(source, /task\.status === 'complete' && !task\.result/)
})

test('18 return controls are real RouterLinks with a clear accessible breadcrumb', () => {
  for (const path of ['src/presentation/pages/results/ResultDetailPage.vue', 'src/presentation/pages/tasks/TaskDetailPage.vue']) {
    assert.match(sources[path], /<RouterLink :to="returnTarget">/)
    assert.match(sources[path], /aria-label="面包屑"/)
  }
  assert.match(sources['src/presentation/pages/expert/ProfessionalToolPage.vue'], /<RouterLink :to="returnTarget">/)
  assert.match(sources['src/presentation/pages/expert/ProfessionalToolPage.vue'], /<RouterLink :to="returnTarget">[\s\S]*?\{\{ returnLabel \}\}/)
  assert.match(sources['src/presentation/pages/expert/ProfessionalToolPage.vue'], /aria-label="工具导航"/)
})

test('19 P7 adds no raw route/state terms to visible P7 handoff templates', () => {
  const visible = [
    sources['src/presentation/pages/fields/FieldDetailPage.vue'],
    sources['src/presentation/pages/results/ResultDetailPage.vue'],
    sources['src/presentation/pages/tasks/TaskDetailPage.vue'],
    sources['src/presentation/pages/expert/ProfessionalToolPage.vue'],
    sources['src/presentation/pages/knowledge/KnowledgePage.vue'],
  ].map(template).join('\n')
  assert.doesNotMatch(visible, /\{\{[^}]*?(?:origin|returnTo|fieldId|resultId|taskId|context payload|router state)/i)
})

test('20 Admin remains role gated and no P7 navigation changes Primary IA', async () => {
  const routes = await read('src/router/routes.ts')
  const navigation = await read('src/presentation/navigation/navigationModel.ts')
  assert.match(routes, /path: '\/admin'[\s\S]*requiredCapability: 'can_view_source_governance'/)
  assert.doesNotMatch(navigation, /key: ['"](?:knowledge|admin)['"]/) 
})
