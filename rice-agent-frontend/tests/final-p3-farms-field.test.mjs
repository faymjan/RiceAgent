import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(new URL(`../${path}`, import.meta.url), 'utf8')

test('P3 keeps Farm collection inside the existing authorized scope and supports an explicit farm route', async () => {
  const [routes, farms] = await Promise.all([read('src/router/routes.ts'), read('src/presentation/pages/farms/FarmsPage.vue')])
  assert.match(routes, /path: '\/farms\/:farmId'/)
  assert.match(farms, /搜索农场或田块/)
  assert.match(farms, /无法访问该农场/)
  assert.doesNotMatch(farms, /添加田块|创建农场/)
})

test('P3 Field Business Center preserves the frozen four-tab and authorized route model', async () => {
  const field = await read('src/presentation/pages/fields/FieldDetailPage.vue')
  for (const label of ['概览', '数据', '生产记录', '成果']) assert.match(field, new RegExp(`label: '${label}'`))
  assert.match(field, /normalizeFieldTab\(route\.query\.tab\)/)
  assert.match(field, /applyAuthorizedWorkspace|useFieldPage/)
})

test('P3 adds a Field AI sidecar instead of embedding a second Assistant', async () => {
  const [field, sidecar] = await Promise.all([read('src/presentation/pages/fields/FieldDetailPage.vue'), read('src/presentation/components/fields/FieldAISidecar.vue')])
  assert.match(field, /FieldAISidecar/)
  assert.match(sidecar, /打开智能助手/)
  assert.match(sidecar, /当前已确认的田块和生产季/)
  assert.doesNotMatch(sidecar, /textarea|composer|聊天记录/i)
})

test('P3 keeps Field Data and result summary truth-safe', async () => {
  const [data, results, adapter] = await Promise.all([read('src/presentation/components/fields/FieldData.vue'), read('src/presentation/components/fields/FieldResults.vue'), read('src/adapters/farmPresentation.ts')])
  assert.match(data, /没有可核验的空间地图或成果文件/)
  assert.match(data, /让 AI 解释此数据/)
  assert.match(results, /真实、匹配且可读的成果/)
  assert.match(adapter, /波段对应关系尚未确认，当前不能用于多光谱处方分析/)
  assert.doesNotMatch(`${data}\n${results}`, /下载地图|置信度|完成率/)
})

test('P3 leaves P1 shell and P2 Assistant body untouched', async () => {
  const [shell, assistant] = await Promise.all([read('src/presentation/layouts/AppShell.vue'), read('src/presentation/pages/assistant/AssistantPage.vue')])
  assert.match(shell, /GlobalSidebar/)
  assert.match(assistant, /AssistantComposer/)
})

test('P3.1 Farms and Field fixtures contain only natural business-facing names', async () => {
  const fixture = await read('tests/fixtures/final-ui-visual-fixture-backend.mjs')
  assert.doesNotMatch(fixture, /用于验证列表扫描与截断表现|视觉压力测试|测试验收员/)
  assert.match(fixture, /北片试验田（高标准农田水稻新品种示范区）/)
  assert.match(fixture, /东区一号田 2026-08-18 RGB 正射影像\.tif/)
})

test('P3.1 Records map every operation enum to product copy without snake_case leaks', async () => {
  const adapter = await read('src/adapters/farmPresentation.ts')
  assert.match(adapter, /irrigation: '灌溉'/)
  assert.match(adapter, /field_scouting: '田间巡查'/)
  assert.match(adapter, /operationTypeDisplay\(record\.operation_type\)/)
  assert.doesNotMatch(adapter, /detail: record\.operation_type/)
})

test('P3.1 long natural business labels remain safely constrained in Farm rows', async () => {
  const fieldRow = await read('src/presentation/components/farms/FieldCard.vue')
  assert.match(fieldRow, /minmax\(0, 1fr\)/)
  assert.match(fieldRow, /overflow: hidden; text-overflow: ellipsis; white-space: nowrap/)
  assert.match(fieldRow, /@media \(max-width: 767px\)/)
})

test('P3.1.1 direct Field routes default to a complete Overview before visual capture', async () => {
  const [field, overview, ready] = await Promise.all([
    read('src/presentation/pages/fields/FieldDetailPage.vue'),
    read('src/presentation/components/fields/FieldOverview.vue'),
    import(new URL('./fixtures/p3_1_1-field-overview-ready.mjs', import.meta.url)),
  ])
  assert.match(field, /normalizeFieldTab\(route\.query\.tab\)/)
  assert.match(field, /<FieldOverview v-if="activeTab === 'overview'"/)
  assert.equal(ready.FIELD_OVERVIEW_READY_SELECTORS.activeOverviewTab, '#field-detail-tab-overview[aria-selected="true"]')
  for (const className of ['field-overview__situation', 'field-overview__data-list', 'field-overview__timeline']) assert.match(overview, new RegExp(className))
  assert.equal(ready.isFieldOverviewReady({ routeResolved: true, loading: false, workspace: true, header: true, overview: true, summary: true, dataReadiness: true, records: true, activeOverviewTab: true }), true)
  assert.equal(ready.isFieldOverviewReady({ routeResolved: true, loading: false, workspace: true, header: true, overview: false, summary: true, dataReadiness: true, records: true, activeOverviewTab: true }), false)
})
