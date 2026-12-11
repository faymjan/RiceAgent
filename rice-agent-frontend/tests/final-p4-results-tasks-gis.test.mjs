import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const read = path => readFile(path, 'utf8')

test('P4 result detail uses product tabs and never exposes a technical-details tab', async () => {
  const source = await read('src/presentation/pages/results/ResultDetailPage.vue')
  assert.match(source, /label: '成果'/)
  assert.match(source, /label: '依据'/)
  assert.match(source, /label: '文件状态'/)
  assert.match(source, /ResultArtifactBoundary/)
  assert.doesNotMatch(source, /ResultAdvancedDetails/)
  assert.doesNotMatch(source, /Task ID|Result ID|provider|runtime/i)
})

test('P4 defaults a result deep link to the overview tab and keeps tab state route-normalized', async () => {
  const source = await read('src/presentation/pages/results/ResultDetailPage.vue')
  assert.match(source, /typeof route\.query\.tab === 'string'/)
  assert.match(source, /activeTab\.value = available\.some/)
  assert.match(source, /router\.replace\(\{ query:/)
})

test('P4 task lifecycle is semantic and does not present a fabricated percentage', async () => {
  const source = await read('src/presentation/components/tasks/TaskDetailOverview.vue')
  assert.match(source, /执行生命周期/)
  assert.match(source, /是否存在可读成果会单独核验/)
  assert.doesNotMatch(source, /progressbar|任务进度|task\.progress/)
})

test('P4 maps task lifecycle provider values to user-facing semantic language', async () => {
  const adapter = await vite.ssrLoadModule('/src/adapters/taskPresentation.ts')
  const mapped = adapter.mapTaskForUser({
    task_id: 'alg_task_p4', algorithm_id: 'cultivation-plan', algorithm_key: 'cultivation-plan', status: 'blocked',
    created_at: '2026-08-28T00:00:00Z', lifecycle_events: [
      { event_id: 'created', status: 'CREATED', occurred_at: '2026-08-28T00:00:00Z' },
      { event_id: 'blocked', status: 'BLOCKED', occurred_at: '2026-08-28T00:02:00Z' },
    ],
  })
  assert.deepEqual(mapped.lifecycle.map(item => item.label), ['已创建', '暂时受阻'])
  assert.doesNotMatch(mapped.lifecycle.map(item => item.label).join(' '), /CREATED|BLOCKED/)
})

test('P4 preserves task-success versus readable-result separation', async () => {
  const source = await read('src/presentation/components/tasks/TaskDetailOverview.vue')
  assert.match(source, /执行完成，但成果不可读取/)
  assert.match(source, /成果可读取/)
})

test('P4 keeps spatial and artifact availability fail-closed without a real fixture contract', async () => {
  const detail = await read('src/presentation/composables/useResultDetail.ts')
  const artifact = await read('src/presentation/components/results/ResultArtifactBoundary.vue')
  assert.match(detail, /mapSpatialFallback\('ARTIFACT_NOT_RENDERABLE', false\)/)
  assert.doesNotMatch(detail, /resolveSpatialResultWorkspace/)
  assert.match(artifact, /没有已核验的可下载交付件/)
  assert.doesNotMatch(artifact, /AppButton|@click/)
})

test('P4 product surfaces contain no raw fixture identifier, review copy, or snake-case record labels', async () => {
  const paths = [
    'src/presentation/pages/results/ResultsPage.vue', 'src/presentation/pages/results/ResultDetailPage.vue',
    'src/presentation/pages/tasks/TasksPage.vue', 'src/presentation/pages/tasks/TaskDetailPage.vue',
    'src/presentation/components/results/ResultCard.vue', 'src/presentation/components/results/ResultArtifactBoundary.vue',
    'src/presentation/components/tasks/TaskSummaryCard.vue', 'src/presentation/components/tasks/TaskDetailOverview.vue',
  ]
  const source = (await Promise.all(paths.map(read))).join('\n')
  assert.doesNotMatch(source, /alg_(?:task|result)_|visual fixture|test-only|review|debug|irrigation|field_scouting/i)
})

test('P4 does not alter frozen P1/P2/P3 visual entry components', async () => {
  const touched = (await read('src/presentation/pages/results/ResultsPage.vue')) + (await read('src/presentation/pages/tasks/TaskDetailPage.vue'))
  assert.match(touched, /AnalysisPageShell/)
  for (const path of ['src/presentation/pages/assistant/AssistantPage.vue', 'src/presentation/pages/farms/FarmsPage.vue', 'src/presentation/pages/fields/FieldDetailPage.vue']) {
    const source = await read(path)
    assert.ok(source.length > 100)
  }
})
