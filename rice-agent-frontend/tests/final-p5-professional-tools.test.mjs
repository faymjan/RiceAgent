import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const configModule = await vite.ssrLoadModule('/src/presentation/config/expertToolConfigs.ts')
const adapter = await vite.ssrLoadModule('/src/adapters/expert.ts')
const read = path => readFile(path, 'utf8')
const visibleTemplate = source => source.split('<script')[0].replace(/<[^>]+>/g, ' ').replace(/\{\{[\s\S]*?\}\}/g, ' ')
const asset = (overrides = {}) => ({ asset_id: 'asset_m3m_001', asset_name: '东区一号田多光谱影像', asset_kind: 'UAV Multispectral / M3M', sensor_type: 'm3m_multispectral', status: 'registered', eligibility: 'CANDIDATE', eligibility_reason: '波段映射已确认', has_result: false, ...overrides })

test('P5 exposes one main agent with exactly five named professional workflows', () => {
  const configs = configModule.EXPERT_TOOL_CONFIGS
  assert.equal(configModule.EXPERT_TOOL_KEYS.length, 5)
  assert.deepEqual(configModule.EXPERT_TOOL_KEYS.map(key => configs[key].indexTitle), ['栽培方案', '生育期', '无人机 RGB 追肥处方', '无人机多光谱追肥处方', '卫星追肥处方'])
  assert.deepEqual(new Set(configModule.EXPERT_TOOL_KEYS.map(key => configs[key].archetype)), new Set(['planning', 'prediction', 'spatial_prescription']))
})

test('P5 index states purpose, required context or data, current readiness, and workspace entry', async () => {
  const source = await read('src/presentation/pages/expert/ExpertIndexPage.vue')
  assert.match(source, /tool\.purpose[\s\S]*requirements\(tool\)[\s\S]*readiness\(tool\)[\s\S]*进入工作区/)
  assert.doesNotMatch(source, /AppCard|score|排名|推荐率/)
})

test('P5 removes singleton category duplicate identity while preserving the five-tool index', async () => {
  const source = await read('src/presentation/pages/expert/ExpertIndexPage.vue')
  assert.match(source, /planning: \{ eyebrow: '规划', title: '生产规划'/)
  assert.match(source, /prediction: \{ eyebrow: '预测', title: '生产进程预测'/)
  assert.doesNotMatch(source, /planning: \{ eyebrow: '规划', title: '栽培方案'/)
  assert.doesNotMatch(source, /prediction: \{ eyebrow: '预测', title: '生育期'/)
})

test('P5 detail keeps the shared Context to Readiness to Parameters to Execute grammar', async () => {
  const source = await read('src/presentation/pages/expert/ProfessionalToolPage.vue')
  assert.match(source, /ContextSelector[\s\S]*DataReadinessSummary[\s\S]*EligibilitySummary[\s\S]*StandardParameters[\s\S]*SubmitArea/)
  assert.doesNotMatch(source, /useExpertMode|AdvancedParameters/)
})

test('P5 context binding requires real Farm Field Season selection and never renders raw identifiers', async () => {
  const source = await read('src/presentation/components/expert/ContextSelector.vue')
  assert.match(source, /selectFarm[\s\S]*selectField[\s\S]*selectSeason/)
  assert.doesNotMatch(visibleTemplate(source), /farm_id|field_id|season_id|provider/i)
})

test('P5 uses the canonical visible dose labels and retains the existing payload contract', async () => {
  const source = await read('src/presentation/components/expert/StandardParameters.vue')
  assert.match(source, /自动[\s\S]*自定义范围[\s\S]*kg\/亩/)
  assert.doesNotMatch(visibleTemplate(source), />\s*(?:AUTO|USER_RANGE)\s*</)
  assert.equal(adapter.validateDoseRange('USER_RANGE', 8, 10), '')
  assert.match(adapter.validateDoseRange('USER_RANGE', 12, 8), /最低用量不能高于最高用量/)
})

test('P5 M3M data without confirmed band mapping is fail-closed and exposes no execute CTA', async () => {
  const mapped = adapter.mapExpertAsset(asset({ eligibility: 'NOT_ELIGIBLE', eligibility_reason: 'BAND_MAPPING_UNRESOLVED' }), 'multispectral')
  assert.equal(mapped.eligible, false)
  assert.equal(mapped.message, '需要确认波段信息')
  const page = await read('src/presentation/pages/expert/ProfessionalToolPage.vue')
  const submit = await read('src/presentation/components/expert/SubmitArea.vue')
  assert.match(page, /波段信息尚未得到可信确认[\s\S]*不能执行/)
  assert.match(submit, /v-if="canSubmit"/)
  assert.doesNotMatch(visibleTemplate(submit), /强制执行|继续执行|RGB 回退/)
})

test('P5 task and readable-result handoff are separate user actions', async () => {
  const source = await read('src/presentation/composables/useExpertTool.ts')
  const submit = await read('src/presentation/components/expert/SubmitArea.vue')
  assert.match(source, /response\.result_id[\s\S]*createdResultId\.value[\s\S]*response\.registry_task_id[\s\S]*createdTaskId\.value/)
  assert.match(source, /openExistingTask[\s\S]*ROUTE_NAMES\.taskDetail[\s\S]*openExistingResult[\s\S]*ROUTE_NAMES\.resultDetail/)
  assert.match(submit, /任务完成不等于成果可读取/)
})

test('P5 normal product copy contains no raw enums, fixture labels, review copy, or diagnostic metrics', async () => {
  const files = ['src/presentation/pages/expert/ExpertIndexPage.vue', 'src/presentation/pages/expert/ProfessionalToolPage.vue', 'src/presentation/components/expert/ToolHeader.vue', 'src/presentation/components/expert/ContextSelector.vue', 'src/presentation/components/expert/InputAssetSelector.vue', 'src/presentation/components/expert/StandardParameters.vue', 'src/presentation/components/expert/EligibilitySummary.vue', 'src/presentation/components/expert/SubmitArea.vue']
  const copy = (await Promise.all(files.map(read))).map(visibleTemplate).join('\n')
  assert.doesNotMatch(copy, /AUTO|USER_RANGE|ready_to_create_task|BAND_MAPPING_UNRESOLVED|fixture|review|debug|implementation|PNC|\bNc\b|NNI/i)
})

test('P5 professional routes reuse the canonical routes and accepted context rail', async () => {
  const routes = await read('src/router/routes.ts')
  assert.match(routes, /path: '\/expert'[\s\S]*context: productionContext/)
  for (const suffix of ['cultivation', 'phenology', 'rgb', 'multispectral', 'satellite']) assert.match(routes, new RegExp(`path: '\\/expert\\/${suffix}'[\\s\\S]*context: productionContext`))
  assert.doesNotMatch(routes, /path: '\/tools'/)
})
