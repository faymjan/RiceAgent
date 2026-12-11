import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const read = path => readFile(path, 'utf8')
const files = {
  routes: 'src/router/routes.ts',
  farms: 'src/presentation/pages/farms/FarmsPage.vue',
  farmGroup: 'src/presentation/components/farms/FarmGroup.vue',
  fieldRow: 'src/presentation/components/farms/FieldCard.vue',
  field: 'src/presentation/pages/fields/FieldDetailPage.vue',
  overview: 'src/presentation/components/fields/FieldOverview.vue',
  data: 'src/presentation/components/fields/FieldData.vue',
  records: 'src/presentation/components/fields/FieldRecords.vue',
  results: 'src/presentation/components/fields/FieldResults.vue',
  context: 'src/presentation/components/production/ProductionContextPanel.vue',
  fieldState: 'src/presentation/composables/useFieldPage.ts',
}
const source = Object.fromEntries(await Promise.all(Object.entries(files).map(async ([key, path]) => [key, await read(path)])))
const productionSource = Object.values(source).join('\n')
const visibleTemplate = value => value.split('<script')[0].replace(/<[^>]+>/g, ' ').replace(/\{\{[\s\S]*?\}\}/g, ' ')

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const farmAdapter = await vite.ssrLoadModule('/src/adapters/farmPresentation.ts')
const readability = await vite.ssrLoadModule('/src/utils/resultReadability.ts')

const farm = { farm_id: 'farm_1', org_id: 'org_1', farm_name: '示范农场', created_at: '', updated_at: '' }
const field = { field_id: 'field_1', farm_id: 'farm_1', field_name: '三号田', area_mu: 87.5, created_at: '', updated_at: '' }
const workspace = {
  farms: [farm], fields: [field],
  seasons: [
    { season_id: 'season_1', farm_id: 'farm_1', field_id: 'field_1', season_name: '2025 水稻季', year: 2025, crop: 'rice', created_at: '', updated_at: '' },
    { season_id: 'season_2', farm_id: 'farm_1', field_id: 'field_1', season_name: '2026 水稻季', year: 2026, crop: 'rice', created_at: '', updated_at: '' },
  ],
  assets: [], recent_results: [], recent_tasks: [],
}

test('1 Production routes keep stable paths and provide the named Context Panel', () => {
  assert.match(source.routes, /productionContext = \(\) => import\('@\/presentation\/components\/production\/ProductionContextPanel\.vue'\)/)
  assert.match(source.routes, /path: '\/farms'[\s\S]*context: productionContext/)
  assert.match(source.routes, /path: '\/fields\/:fieldId'[\s\S]*context: productionContext/)
  assert.match(source.routes, /contextPanel: 'persistent'/)
})

test('2 P7 Knowledge does not add a separate GIS or map route', () => {
  assert.match(source.routes, /path: ['"]\/knowledge/)
  assert.doesNotMatch(source.routes, /path: ['"]\/(?:gis|map)/)
})

test('3 Farms uses the frozen Standard layout authority', () => {
  assert.match(source.farms, /AppPageLayout[\s\S]*width="standard"/)
  assert.deepEqual(source.farms.split(/\r?\n/).filter(line => !line.trim().startsWith('@media') && /max-width:\s*\d+px/.test(line)), [])
})

test('4 Farms uses the Final Freeze product name', () => {
  assert.match(source.farms, /AppPageHeader title="我的农田"/)
})

test('5 Farms renders an explicit Farm section and Field list hierarchy', () => {
  assert.match(source.farms, /farms-page__hierarchy/)
  assert.match(source.farmGroup, /<section[\s\S]*<ul class="farm-group__fields"/)
  assert.match(source.farmGroup, /已授权田块/)
})

test('6 Field objects are accessible rows rather than dashboard cards', () => {
  assert.match(source.fieldRow, /<li class="field-row">/)
  assert.match(source.fieldRow, /<button[\s\S]*aria-label/)
  assert.doesNotMatch(source.fieldRow, /AppCard|app-shadow/)
})

test('7 Farm hierarchy only expresses real Season counts and never guesses one', () => {
  const groups = farmAdapter.groupAuthorizedFarms(workspace)
  assert.equal(groups[0].fields[0].seasonLabel, '2 个生产季')
  assert.doesNotMatch(visibleTemplate(source.farms + source.fieldRow), /预计产量|推荐生产季|默认生产季/)
})

test('8 Field is a Standard workspace with one stable shell', () => {
  assert.match(source.field, /AppPageLayout[\s\S]*width="standard"/)
  assert.match(source.field, /field-page__workspace/)
  assert.deepEqual(source.field.split(/\r?\n/).filter(line => !line.trim().startsWith('@media') && /max-width:\s*\d+px/.test(line)), [])
})

test('9 Field keeps the four route-driven scoped sections', () => {
  for (const label of ['概览', '数据', '生产记录', '成果']) assert.match(source.field, new RegExp(`label: '${label}'`))
  assert.match(source.field, /normalizeFieldTab\(route\.query\.tab\)/)
  assert.match(source.field, /router\.push\([\s\S]*query:/)
})

test('10 Field header communicates confirmed authorization and a non-guessed Season', () => {
  assert.match(source.field, /授权田块已确认/)
  assert.match(source.field, /state\.field\.value\.seasonLabel/)
})

test('11 Field to Workbench handoff requires the confirmed context identity', () => {
  assert.match(source.field, /context\.currentField\?\.field_id === state\.field\.value\.fieldId/)
  assert.match(source.field, /ROUTE_NAMES\.assistant/)
})

test('12 Production Context consumes existing context and workspace authorities', () => {
  assert.match(source.context, /useContextStore\(\)/)
  assert.match(source.context, /useWorkspaceStore\(\)/)
  assert.doesNotMatch(source.context, /defineStore|localStorage|sessionStorage/)
})

test('13 Field switching navigates for canonical authorization instead of confirming route params locally', () => {
  assert.match(source.context, /ROUTE_NAMES\.fieldDetail[\s\S]*params: \{ fieldId: field\.field_id \}/)
  assert.doesNotMatch(source.context, /setRequestedFieldIntent\(value\)/)
})

test('14 Season switching only accepts authorized store membership and refreshes the route-local Field data', () => {
  assert.match(source.context, /contextStore\.selectSeason\(value\)/)
  assert.match(source.fieldState, /watch\(\(\) => context\.selection\.seasonId/)
  assert.match(source.fieldState, /seasonId !== \(current\.selectedSeason\?\.season_id \|\| ''\)[\s\S]*load\(\)/)
})

test('15 Production Context hides empty Data Activity and Output tabs', () => {
  assert.match(source.context, /assetRows\.value\.length \? \[\{ id: 'data'/)
  assert.match(source.context, /taskRows\.value\.length \? \[\{ id: 'activity'/)
  assert.match(source.context, /workspaceStore\.existingResults\.length \? \[\{ id: 'output'/)
})

test('16 Production Context preserves multispectral fail-closed guidance', () => {
  assert.match(source.context, /BAND_MAPPING_UNRESOLVED/)
  assert.match(source.context, /不会根据文件名或内容猜测波段/)
})

test('17 Overview uses sections rows and one legitimate Result entity card only', () => {
  assert.doesNotMatch(source.overview, /<AppCard/)
  assert.match(source.overview, /field-overview__data-list/)
  assert.match(source.overview, /ResultCard/)
})

test('18 Field Data keeps the existing scoped upload component and refresh contract', () => {
  assert.doesNotMatch(source.data, /<AppCard/)
  assert.match(source.data, /ImageryUploadCenter\.vue/)
  assert.match(source.data, /:farm-id="farmId"[\s\S]*:field-id="fieldId"[\s\S]*:season-id="seasonId"/)
  assert.match(source.data, /emit\("uploaded"\)/)
})

test('19 Records keep capability-gated legacy write surfaces without per-record cards', () => {
  assert.doesNotMatch(source.records, /<AppCard/)
  assert.match(source.records, /v-if="canManageOperations"/)
  assert.match(source.records, /v-if="canManageFertilizer"/)
  assert.match(source.records, /FarmOperationRecordsPanel\.vue[\s\S]*FertilizerRecordsPanel\.vue/)
})

test('20 Field Results remains a scoped summary and does not redesign Result detail', () => {
  assert.match(source.results, /只展示当前授权田块内真实、匹配且可读的成果/)
  assert.match(source.fieldState, /resolveAuthorizedResultsForField/)
  assert.doesNotMatch(source.overview + source.data + source.records + source.results, /GIS|mapbox|leaflet|ResultDetailPage/)
})

test('21 Task success remains insufficient without a matching authorized Result', () => {
  const response = { task_id: 'task_1', status: 'result_ingested', result: null, result_files: [] }
  assert.equal(readability.isReadableAuthorizedResult('task_1', response), false)
})

test('22 Field stale response and cross-scope guards remain present', () => {
  assert.match(source.fieldState, /requestEpoch !== epoch/)
  assert.match(source.fieldState, /scope !== scopeKey\(\)/)
  assert.match(source.fieldState, /controller\?\.abort\(\)/)
})

test('23 P3 Production source adds no hardcoded colors or arbitrary page width', () => {
  assert.doesNotMatch(productionSource, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
  const arbitrary = productionSource.split(/\r?\n/).filter(line => !line.trim().startsWith('@media') && /max-width:\s*\d+px/.test(line))
  assert.deepEqual(arbitrary, [])
})

test('24 P3 Production source contains no direct or nested AppCard', () => {
  assert.equal((productionSource.match(/<AppCard\b/g) || []).length, 0)
  assert.doesNotMatch(productionSource, /<AppCard[\s\S]{0,800}<AppCard/)
})

test('25 responsive Production Context uses persistent desktop and focus-managed compact Drawer', () => {
  assert.match(source.farms, /AppDrawer :open="compactOpen"/)
  assert.match(source.field, /AppDrawer :open="compactOpen"/)
  assert.match(source.farms + source.field, /@media \(max-width: 767px\)/)
})

test('26 Production hierarchy and Field tabs expose list heading tab and panel semantics', () => {
  assert.match(source.farmGroup, /aria-labelledby/)
  assert.match(source.field, /role="tabpanel"/)
  assert.match(source.field, /aria-labelledby="`field-detail-tab-/)
  assert.match(source.field, /role="alert"/)
})

test('27 normal Production presentation exposes names and no raw identifiers', () => {
  const template = [source.farms, source.farmGroup, source.fieldRow, source.field, source.overview, source.data, source.records, source.results, source.context].map(visibleTemplate).join('\n')
  assert.doesNotMatch(template, /farm_id|field_id|season_id|asset_id|result_id|task_id|checksum|storage_path/i)
})

test('28 no fake Production data or module-specific color system is introduced', () => {
  assert.doesNotMatch(productionSource, /mock farm|fake field|fake season|fake imagery|fake result|farm green|data blue|record orange/i)
  assert.doesNotMatch(productionSource, /app-color-(?:farm|data)|surface-farm/)
})
