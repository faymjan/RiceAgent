import { assertFrozenColors } from './helpers/final-product-style.mjs'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())

const readability = await vite.ssrLoadModule('/src/utils/resultReadability.ts')
const resultAdapter = await vite.ssrLoadModule('/src/adapters/resultPresentation.ts')
const taskAdapter = await vite.ssrLoadModule('/src/adapters/taskPresentation.ts')
const artifactAdapter = await vite.ssrLoadModule('/src/adapters/artifact.ts')
const evidenceAdapter = await vite.ssrLoadModule('/src/adapters/evidence.ts')
const resolver = await vite.ssrLoadModule('/src/presentation/services/resultResolution.ts')
const read = path => readFile(path, 'utf8')

const baseTask = {
  task_id: 'alg_task_demo1', algorithm_id: 'rgb_fertilization', algorithm_key: 'rgb_fertilization', downstream_task_id: null,
  status: 'finished', pct: 100, message: 'done', source_system: 'agent', source_module: 'assistant', farm_id: 'farm_1',
  field_id: 'field_1', season_id: 'season_1', asset_id: 'asset_1', created_by: 'user_1', org_id: 'org_1',
  created_at: '2026-08-20T08:00:00Z', started_at: '2026-08-20T08:01:00Z', finished_at: '2026-08-20T08:05:00Z',
  error_message: null, numeric_result_allowed: true, has_result: true,
}
const baseResult = {
  task_id: baseTask.task_id, algorithm_id: 'rgb_fertilization', status: 'result_ingested', message: 'ok', numeric_result_allowed: true,
  result: {
    id: 'alg_result_demo1', task_id: baseTask.task_id, algorithm_id: 'rgb_fertilization', algorithm_key: 'rgb_fertilization',
    algorithm_version: '1', status: 'ready', result_summary_json: { summary: '真实处方已完成。' },
    metrics_json: { min_rate_kg_per_mu: 8, mean_rate_kg_per_mu: 8.9482, max_rate_kg_per_mu: 10 }, quality_json: null,
    warnings_json: [], risk_tags_json: [], numeric_result_allowed: true, metadata_path: null, raw_metadata_json: null,
    created_at: '2026-08-20T08:05:00Z', updated_at: '2026-08-20T08:05:00Z',
  },
  result_files: [{ file_id: 'file_1', file_type: 'dji', file_name: 'machine.zip', size_bytes: 1024, checksum: null,
    artifact_role: 'recommended', created_at: '', proxy_download_url: '/api/algorithms/tasks/alg_task_demo1/result/files/file_1/download', availability: 'available', status: 'ready' }],
  cached: false,
}
const listPage = items => ({ items, total: items.length, limit: 10, offset: 0 })
const services = ({ items = [baseTask], response = baseResult, task = baseTask } = {}) => ({
  listTasks: async () => listPage(items), getTask: async () => task, getResult: async () => response,
})

test('1 canonical gate accepts only matching real authorized result identity', () => {
  assert.equal(readability.isReadableAuthorizedResult(baseTask.task_id, baseResult), true)
})

test('2 successful task without a real Result remains unreadable', () => {
  assert.equal(readability.isReadableAuthorizedResult(baseTask.task_id, { ...baseResult, result: null }), false)
})

test('3 mismatched task and Result remain unreadable', () => {
  assert.equal(readability.isReadableAuthorizedResult(baseTask.task_id, { ...baseResult, result: { ...baseResult.result, task_id: 'alg_task_other' } }), false)
})

test('4 result_ingested does not make an invalid identifier readable', () => {
  assert.equal(readability.isReadableAuthorizedResult(baseTask.task_id, { ...baseResult, result: { ...baseResult.result, id: 'result_fake' } }), false)
})

test('5 authorized resolver returns a matching readable result', async () => {
  const found = await resolver.resolveAuthorizedResultById('alg_result_demo1', undefined, services())
  assert.equal(found?.task.task_id, baseTask.task_id)
})

test('6 unknown Result ID resolves to not found without inventing data', async () => {
  assert.equal(await resolver.resolveAuthorizedResultById('alg_result_unknown', undefined, services()), null)
})

test('7 unsafe Result ID is rejected before network resolution', async () => {
  let calls = 0
  const service = services(); service.listTasks = async () => { calls += 1; return listPage([]) }
  assert.equal(await resolver.resolveAuthorizedResultById('../secret', undefined, service), null)
  assert.equal(calls, 0)
})

test('8 resolver cannot expose a Result absent from authorized task pages', async () => {
  assert.equal(await resolver.resolveAuthorizedResultById('alg_result_demo1', undefined, services({ items: [] })), null)
})

test('9 resolver revalidates task and Result after finding a candidate', async () => {
  let resultCalls = 0
  const service = services()
  service.getResult = async () => (++resultCalls === 1 ? baseResult : { ...baseResult, result: { ...baseResult.result, task_id: 'alg_task_other' } })
  assert.equal(await resolver.resolveAuthorizedResultById('alg_result_demo1', undefined, service), null)
  assert.equal(resultCalls, 2)
})

test('10 Results page resolver is explicitly bounded', () => {
  assert.equal(resolver.RESULT_LIST_PAGE_SIZE, 10)
  assert.equal(resolver.RESULT_RESOLVER_MAX_PAGES, 3)
  assert.equal(resolver.RESULT_LIST_MAX_REQUESTS_PER_PAGE, 12)
})

test('11 Results list excludes tasks without has_result before lookups', async () => {
  let resultCalls = 0
  const noResult = { ...baseTask, task_id: 'alg_task_none', has_result: false }
  const service = services({ items: [noResult, baseTask] }); service.getResult = async () => { resultCalls += 1; return baseResult }
  const page = await resolver.resolveAuthorizedResultsPage(1, undefined, service)
  assert.equal(resultCalls, 1); assert.equal(page.resolved.length, 1)
})

test('12 Results list excludes mismatched or invalid registered Results', async () => {
  const page = await resolver.resolveAuthorizedResultsPage(1, undefined, services({ response: { ...baseResult, result: { ...baseResult.result, task_id: 'alg_task_other' } } }))
  assert.equal(page.resolved.length, 0)
})

test('12a Results list excludes FAILED tasks even if has_result is inconsistent', async () => {
  const page = await resolver.resolveAuthorizedResultsPage(1, undefined, services({ items: [{ ...baseTask, status: 'failed', has_result: true }] }))
  assert.equal(page.resolved.length, 0); assert.equal(page.candidates.length, 0)
})

test('12b Results list excludes NOT_ELIGIBLE and band-mapping unresolved tasks', async () => {
  const page = await resolver.resolveAuthorizedResultsPage(1, undefined, services({ items: [{ ...baseTask, integration_status: 'NOT_ELIGIBLE', blocker_code: 'BAND_MAPPING_UNRESOLVED', has_result: true }] }))
  assert.equal(page.resolved.length, 0); assert.equal(page.candidates.length, 0)
})

test('13 result presentation uses human algorithm titles', () => {
  const mapped = resultAdapter.mapAuthorizedResultPresentation(baseTask, baseResult)
  assert.equal(mapped.title, 'RGB 追肥处方')
  assert.doesNotMatch(mapped.title, /rgb_fertilization/i)
})

test('14 fertilizer metrics keep exact kg product fertilizer per mu semantics', () => {
  const mapped = resultAdapter.mapAuthorizedResultPresentation(baseTask, baseResult)
  assert.equal(mapped.metrics.find(item => item.label === '平均施用量').value, '8.95 kg 商品肥/亩')
  assert.equal(mapped.metrics.find(item => item.label === '执行范围').value, '8–10 kg 商品肥/亩')
})

test('15 result presentation uses authorized context labels', () => {
  const mapped = resultAdapter.mapAuthorizedResultPresentation(baseTask, baseResult, { field: '三号田', season: '2026 水稻季', asset: 'RGB 影像' })
  assert.equal(mapped.fieldLabel, '三号田'); assert.equal(mapped.seasonLabel, '2026 水稻季'); assert.equal(mapped.dataSources[0].detail, 'RGB 影像')
})

test('16 artifact grouping uses metadata and preserves controlled download URL', () => {
  const mapped = artifactAdapter.mapArtifactForUser(baseResult.result_files[0])
  assert.equal(mapped.group, 'recommended'); assert.equal(mapped.downloadUrl, baseResult.result_files[0].proxy_download_url)
})

test('17 artifact grouping never guesses from a filename', () => {
  assert.equal(artifactAdapter.mapArtifactForUser({ file_name: 'prescription_machine.zip' }).group, 'technical')
})

test('18 unavailable artifact is never downloadable', () => {
  const mapped = artifactAdapter.mapArtifactForUser({ ...baseResult.result_files[0], availability: 'unavailable' })
  assert.equal(mapped.downloadable, false); assert.equal(mapped.downloadUrl, null)
})

test('19 page-aware evidence retains only trusted page numbers', () => {
  const mapped = evidenceAdapter.mapEvidenceForUser({ source_title: '栽培手册', citation_capability: 'PAGE_LEVEL', page_start: 12, page_end: 13 })
  assert.equal(mapped.capability, 'PAGE_LEVEL'); assert.equal(mapped.trustedPageStart, 12)
})

test('20 source-only evidence never receives a fake page', () => {
  const mapped = evidenceAdapter.mapEvidenceForUser({ source_title: '来源材料', page_start: 7, citation_capability: 'SOURCE_LEVEL_ONLY' })
  assert.equal(mapped.capability, 'SOURCE_LEVEL_ONLY'); assert.equal(mapped.trustedPageStart, null)
})

test('21 structured Result evidence is mapped from real response metadata', () => {
  const response = { ...baseResult, result: { ...baseResult.result, result_summary_json: { evidence: [{ source_title: '施肥指南', citation_capability: 'PAGE_LEVEL', page_start: 5 }] } } }
  const mapped = resultAdapter.mapAuthorizedResultPresentation(baseTask, response)
  assert.equal(mapped.evidence[0].trustedPageStart, 5)
})

test('22 Task status maps to user semantics without raw enum in normal message', () => {
  const mapped = taskAdapter.mapTaskForUser({ ...baseTask, status: 'running', pct: 35 })
  assert.equal(mapped.status, 'working'); assert.equal(mapped.statusLabel, '处理中'); assert.doesNotMatch(mapped.message, /RUNNING/i)
})

test('23 completed Task does not imply a readable Result', () => {
  const mapped = taskAdapter.mapTaskForUser(baseTask, null)
  assert.equal(mapped.status, 'complete'); assert.equal(mapped.result, null); assert.match(mapped.message, /真实、匹配且授权/)
})

test('24 Task detail may link only a real readable Result', () => {
  const result = resultAdapter.mapAuthorizedResultPresentation(baseTask, baseResult)
  assert.equal(taskAdapter.mapTaskForUser(baseTask, result).result.resultId, 'alg_result_demo1')
})

test('25 Demo C band mapping failure gets exact safe user explanation', () => {
  const mapped = taskAdapter.mapTaskForUser({ ...baseTask, status: 'failed', blocker_code: 'BAND_MAPPING_UNRESOLVED' })
  assert.equal(mapped.status, 'needs_attention')
  assert.equal(mapped.message, '这张多光谱影像暂时不能用于分析。当前无法可靠确认波段信息，因此系统没有继续生成处方。')
  assert.ok(mapped.technicalItems.some(item => String(item.value).includes('BAND_MAPPING_UNRESOLVED')))
})

test('26 Results and Tasks pages provide explicit empty states and Assistant CTA', async () => {
  const source = `${await read('src/presentation/pages/results/ResultsPage.vue')}\n${await read('src/presentation/pages/tasks/TasksPage.vue')}`
  assert.match(source, /还没有分析结果/); assert.match(source, /还没有任务记录/); assert.match(source, />问 AI</)
})

test('27 Result detail has three product-facing sections and does not expose Advanced identifiers', async () => {
  const source = await read('src/presentation/pages/results/ResultDetailPage.vue')
  assert.match(source, /结果详情分区/); assert.match(source, /id: 'overview'[^\n]*id: 'evidence'[^\n]*id: 'files'/); assert.doesNotMatch(source, /id: 'advanced'|ResultAdvancedDetails/)
})

test('28 technical identifiers remain outside default Result and Task cards', async () => {
  const source = `${(await read('src/presentation/components/results/ResultCard.vue')).split('<script')[0]}\n${(await read('src/presentation/components/tasks/TaskSummaryCard.vue')).split('<script')[0]}`
  assert.doesNotMatch(source, /Task ID|Result ID|Artifact ID|runtime|provider|result_ingested/i)
})

test('29 downloads use only the existing controlled backend helper', async () => {
  const page = await read('src/presentation/pages/results/ResultDetailPage.vue')
  const api = await read('src/api/algorithms.ts')
  assert.match(page, /downloadAlgorithmRegistryResultFile/); assert.doesNotMatch(page, /window\.open|location\.href/)
  assert.match(api, /fetchAlgorithmRegistryResultFile/); assert.match(api, /proxyDownloadUrl/)
})

test('30 route-local composables guard stale Result and Task responses', async () => {
  const source = `${await read('src/presentation/composables/useResultDetail.ts')}\n${await read('src/presentation/composables/useTaskDetail.ts')}`
  assert.equal((source.match(/requestEpoch !== epoch/g) || []).length >= 4, true)
  assert.equal((source.match(/scope !== scopeKey\(\)/g) || []).length >= 4, true)
  assert.equal((source.match(/controller\?\.abort\(\)/g) || []).length, 2)
})

test('31 P6 pages are mobile responsive and use shared design primitives', async () => {
  const source = `${await read('src/presentation/pages/results/ResultsPage.vue')}\n${await read('src/presentation/pages/results/ResultDetailPage.vue')}\n${await read('src/presentation/pages/tasks/TasksPage.vue')}\n${await read('src/presentation/pages/tasks/TaskDetailPage.vue')}`
  assert.equal((source.match(/@media \(max-width: 767px\)/g) || []).length, 4)
  assert.match(source, /AppPageHeader/); assert.match(source, /AppTabs/)
})

test('32 P6 presentation contains no mock triggers, unreviewed colors, or local paths', async () => {
  const paths = [
    'src/presentation/pages/results/ResultsPage.vue', 'src/presentation/pages/results/ResultDetailPage.vue',
    'src/presentation/pages/tasks/TasksPage.vue', 'src/presentation/pages/tasks/TaskDetailPage.vue',
    'src/presentation/components/results/ResultCard.vue', 'src/presentation/components/results/ResultOverview.vue',
    'src/presentation/components/results/ResultEvidence.vue', 'src/presentation/components/results/ResultFiles.vue',
    'src/presentation/components/tasks/TaskSummaryCard.vue', 'src/presentation/components/tasks/TaskDetailOverview.vue',
  ]
  const source = (await Promise.all(paths.map(read))).join('\n')
  assertFrozenColors(source, paths)
  assert.doesNotMatch(source, /mock result|fake result|hardcoded demo|(?:E|C):\\|\/Users\//i)
})
