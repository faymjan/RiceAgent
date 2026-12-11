import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const resultAdapter = await vite.ssrLoadModule('/src/adapters/resultPresentation.ts')
const taskAdapter = await vite.ssrLoadModule('/src/adapters/taskPresentation.ts')
const readability = await vite.ssrLoadModule('/src/utils/resultReadability.ts')
const evidenceAdapter = await vite.ssrLoadModule('/src/adapters/evidence.ts')
const projectionService = await vite.ssrLoadModule('/src/presentation/services/analysisContextProjection.ts')
const read = path => readFile(path, 'utf8')

const task = {
  task_id: 'alg_task_v2p5', algorithm_id: 'cultivation', algorithm_key: 'cultivation', downstream_task_id: null,
  status: 'finished', pct: 100, message: 'done', source_system: 'agent', source_module: 'assistant', farm_id: 'farm_1',
  field_id: 'field_1', season_id: 'season_1', asset_id: null, created_by: 'user_1', org_id: 'org_1', has_result: true,
  created_at: '2026-08-21T08:00:00Z', started_at: '2026-08-21T08:01:00Z', finished_at: '2026-08-21T08:05:00Z',
  error_message: null, numeric_result_allowed: true, lifecycle_events: [],
}
function response(kind = 'cultivation', summary = {}) {
  return {
    task_id: task.task_id, algorithm_id: kind, status: 'result_ingested', message: 'ok', numeric_result_allowed: true,
    result: { id: 'alg_result_v2p5', task_id: task.task_id, algorithm_id: kind, algorithm_key: kind, algorithm_version: '1', status: 'ready', result_summary_json: summary, metrics_json: {}, quality_json: null, warnings_json: [], risk_tags_json: [], numeric_result_allowed: true, metadata_path: null, raw_metadata_json: null, created_at: '2026-08-21T08:05:00Z', updated_at: '2026-08-21T08:05:00Z' },
    result_files: [], cached: false,
  }
}

test('1 cultivation consumes only real structured stages', () => {
  const mapped = resultAdapter.mapAuthorizedResultPresentation(task, response('cultivation', { summary: '真实方案', stages: [{ stage_name: '后端阶段 A', recommendation: '真实管理动作' }] }))
  assert.deepEqual(mapped.cultivation.stages.map(item => [item.label, item.detail]), [['后端阶段 A', '真实管理动作']])
})
test('2 cultivation missing stages remains empty instead of fabricating phases', () => assert.equal(resultAdapter.mapAuthorizedResultPresentation(task, response()).cultivation.stages.length, 0))
test('3 cultivation maps only returned recommendations', () => assert.equal(resultAdapter.mapAuthorizedResultPresentation(task, response('cultivation', { recommendations: ['后端建议'] })).cultivation.recommendations[0].label, '后端建议'))
test('4 phenology maps provider phenology_dates exactly', () => {
  const mapped = resultAdapter.mapAuthorizedResultPresentation({ ...task, algorithm_key: 'phenology' }, response('phenology', { phenology_dates: { sowing: '2026-06-01', maturity: '2026-09-20' } }))
  assert.deepEqual(mapped.phenology.timeline.map(item => item.value), ['2026-06-01', '2026-09-20'])
})
test('5 phenology does not fabricate a timeline when provider omits dates', () => assert.equal(resultAdapter.mapAuthorizedResultPresentation({ ...task, algorithm_key: 'phenology' }, response('phenology')).phenology.timeline.length, 0))
test('6 phenology prediction does not present model state as a current observed stage', () => assert.equal(resultAdapter.mapAuthorizedResultPresentation({ ...task, algorithm_key: 'phenology' }, response('phenology', { current_stage: '后端当前阶段' })).phenology.currentStage, ''))
test('7 result presentation exposes separate execution and readability labels', () => { const mapped = resultAdapter.mapAuthorizedResultPresentation(task, response()); assert.equal(mapped.executionStatusLabel, '执行已完成'); assert.equal(mapped.readabilityStatusLabel, '成果可读取') })
test('8 Task succeeded without canonical Result stays unreadable', () => { const mapped = taskAdapter.mapTaskForUser(task, null); assert.equal(mapped.result, null); assert.equal(readability.isReadableAuthorizedResult(task.task_id, { ...response(), result: null }), false) })
test('9 mismatched Result remains unreadable', () => assert.equal(readability.isReadableAuthorizedResult(task.task_id, { ...response(), result: { ...response().result, task_id: 'alg_task_other' } }), false))
test('10 source-only evidence never gets a page', () => assert.equal(evidenceAdapter.mapEvidenceForUser({ source_title: '资料', citation_capability: 'SOURCE_LEVEL_ONLY', page_start: 8 }).trustedPageStart, null))
test('11 PAGE_LEVEL requires an actual numeric page', () => assert.equal(evidenceAdapter.mapEvidenceForUser({ source_title: '资料', citation_capability: 'PAGE_LEVEL' }).capability, 'SOURCE_LEVEL_ONLY'))

test('12 stable Analysis routes remain explicit', async () => { const source = await read('src/router/routes.ts'); for (const path of ['/tasks', '/tasks/:taskId', '/results', '/results/:resultId']) assert.match(source, new RegExp(`path: '${path.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}'`)); assert.doesNotMatch(source, /path: '\/analysis'/) })
test('13 all Analysis routes use the persistent Analysis context panel', async () => { const source = await read('src/router/routes.ts'); assert.match(source, /analysisContext/); assert.equal((source.match(/context: analysisContext/g) || []).length, 4) })
test('14 Analysis section nav uses user lifecycle language', async () => { const source = await read('src/presentation/components/analysis/AnalysisSectionNav.vue'); assert.match(source, /进行中与历史/); assert.match(source, /已完成成果/); assert.match(source, /新建分析/) })
test('15 Tasks and Results share one Analysis shell', async () => { const source = `${await read('src/presentation/pages/tasks/TasksPage.vue')}\n${await read('src/presentation/pages/results/ResultsPage.vue')}`; assert.equal((source.match(/AnalysisPageShell/g) || []).length >= 4, true) })
test('16 activity rows are list rows rather than cards', async () => { const source = `${await read('src/presentation/components/tasks/TaskSummaryCard.vue')}\n${await read('src/presentation/components/results/ResultCard.vue')}`; assert.doesNotMatch(source, /<AppCard/); assert.equal((source.match(/role="link"/g) || []).length, 2) })
test('17 activity rows support Enter and Space', async () => { const source = `${await read('src/presentation/components/tasks/TaskSummaryCard.vue')}\n${await read('src/presentation/components/results/ResultCard.vue')}`; assert.equal((source.match(/@keydown\.enter/g) || []).length, 2); assert.equal((source.match(/@keydown\.space\.prevent/g) || []).length, 2) })
test('18 Task detail states completed execution without readable output honestly', async () => assert.match(await read('src/presentation/components/tasks/TaskDetailOverview.vue'), /执行已完成，成果尚不可读取。/))
test('19 Task normal presentation contains no raw technical identifiers', async () => assert.doesNotMatch((await read('src/presentation/components/tasks/TaskDetailOverview.vue')).split('<script')[0], /Task ID|Result ID|provider|runtime|result_ingested/i))
test('20 Result header presents execution and readability separately', async () => { const source = await read('src/presentation/pages/results/ResultDetailPage.vue'); assert.match(source, /executionStatusLabel/); assert.match(source, /readabilityStatusLabel/) })
test('21 export lists only actual artifacts through the protected download handler', async () => {
  const source = await read('src/presentation/pages/results/ResultDetailPage.vue')
  assert.match(source, /state\.result\.value\.artifacts\.length/)
  assert.match(source, /<ResultFiles[^>]+:artifacts="state\.result\.value\.artifacts"[^>]+@download="downloadVerifiedArtifact"/)
  assert.match(source, /<ResultArtifactBoundary v-else/)
  assert.doesNotMatch(source, /files\[0\]/)
})

test('22 embedded result action keeps stable full Result route', async () => { const source = `${await read('src/presentation/components/assistant/AssistantResultCard.vue')}\n${await read('src/presentation/pages/assistant/AssistantPage.vue')}`; assert.match(source, /打开完整结果/); assert.match(source, /ROUTE_NAMES\.resultDetail/) })
test('23 shared Evidence item uses exact source-only boundary copy', async () => assert.match(await read('src/presentation/components/evidence/EvidenceItem.vue'), /来源级引用，无可信页码/))
test('24 shared Evidence citations are keyboard focusable', async () => assert.match(await read('src/presentation/components/evidence/EvidenceItem.vue'), /tabindex="0"/))
test('25 technical artifacts are collapsed by default', async () => { const source = await read('src/presentation/components/artifacts/ArtifactPanel.vue'); assert.match(source, /<details[^>]*class="artifact-panel__technical"/); assert.doesNotMatch(source, /<details[^>]*open/) })
test('26 GIS download is explicitly distinct from map rendering', async () => assert.match(await read('src/presentation/components/artifacts/ArtifactPanel.vue'), /存在 GIS 文件不代表当前网页能够安全渲染地图/))
test('27 P5 frozen spatial renderer created no map canvas or heatmap', () => { const source = execFileSync('git', ['show', 'b079cd5db02b84756714e194f6d5a7eca4d5af95:rice-agent-frontend/src/presentation/components/results/PrescriptionResultRenderer.vue'], { cwd: '..', encoding: 'utf8' }); assert.doesNotMatch(source, /canvas|heatmap|map runtime|leaflet|mapbox/i); assert.match(source, /不创建地图、热力图或图例/) })
test('28 cultivation renderer preserves no-fabricated-stage boundary', async () => assert.match(await read('src/presentation/components/results/CultivationResultRenderer.vue'), /不硬编码整地、分蘖或抽穗阶段内容/))
test('29 phenology renderer preserves no-fabricated-timeline boundary', async () => assert.match(await read('src/presentation/components/results/PhenologyResultRenderer.vue'), /不绘制虚假时间轴/))
test('30 Context projection is a read-only presentation seam', async () => { const source = await read('src/presentation/services/analysisContextProjection.ts'); assert.match(source, /readonly\(projection\)/); assert.doesNotMatch(source, /fetch\(|axios|localStorage|defineStore/) })
test('31 stale route-local AbortController guards remain present', async () => { const source = `${await read('src/presentation/composables/useTaskDetail.ts')}\n${await read('src/presentation/composables/useResultDetail.ts')}`; assert.equal((source.match(/controller\?\.abort\(\)/g) || []).length, 2); assert.equal((source.match(/scope !== scopeKey\(\)/g) || []).length >= 4, true) })
test('32 controlled downloads still use the existing helper only', async () => { const source = await read('src/presentation/pages/results/ResultDetailPage.vue'); assert.match(source, /downloadAlgorithmRegistryResultFile/); assert.doesNotMatch(source, /window\.open|location\.href/) })
test('33 Analysis surfaces cover tablet and mobile breakpoints', async () => { const source = `${await read('src/presentation/components/analysis/AnalysisPageShell.vue')}\n${await read('src/presentation/pages/results/ResultDetailPage.vue')}`; assert.match(source, /max-width: 1023px/); assert.match(source, /max-width: 767px/) })
test('34 Analysis production SFCs add no hardcoded colors', async () => { const files = ['src/presentation/components/analysis/AnalysisPageShell.vue','src/presentation/components/analysis/AnalysisContextPanel.vue','src/presentation/components/evidence/EvidencePanel.vue','src/presentation/components/artifacts/ArtifactPanel.vue','src/presentation/pages/tasks/TasksPage.vue','src/presentation/pages/results/ResultDetailPage.vue']; const source = (await Promise.all(files.map(read))).join('\n'); assert.doesNotMatch(source, /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i) })
test('35 Analysis shell uses the frozen standard width token', async () => { const source = await read('src/presentation/components/analysis/AnalysisPageShell.vue'); assert.match(source, /max-width: var\(--v2-content-standard\)/); assert.doesNotMatch(source, /\.analysis-page-shell\s*\{[^}]*max-width:\s*\d+px/) })
test('36 projection owner cleanup cannot clear a newer route projection', () => { const oldOwner = Symbol(); const newOwner = Symbol(); projectionService.publishAnalysisContext(oldOwner, { mode: 'activity', title: 'old', scope: [], inputSummary: [], activity: null, output: null }); projectionService.publishAnalysisContext(newOwner, { mode: 'output', title: 'new', scope: [], inputSummary: [], activity: null, output: null }); projectionService.clearAnalysisContext(oldOwner); assert.equal(projectionService.useAnalysisContextProjectionReader().value.title, 'new'); projectionService.clearAnalysisContext(newOwner) })
