import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const read = path => readFile(path, 'utf8')
const files = {
  routes: 'src/router/routes.ts', names: 'src/router/routeNames.ts', navigation: 'src/presentation/navigation/navigationModel.ts',
  page: 'src/presentation/pages/assets/AssetsPage.vue', context: 'src/presentation/components/assets/AssetContextPanel.vue',
  row: 'src/presentation/components/assets/AssetRow.vue', detail: 'src/presentation/components/assets/AssetDetailPanel.vue',
  fieldData: 'src/presentation/components/fields/FieldData.vue', fieldPage: 'src/presentation/pages/fields/FieldDetailPage.vue',
  upload: 'src/components/rice-agent/ImageryUploadCenter.vue', composable: 'src/presentation/composables/useAssetCatalog.ts',
  service: 'src/presentation/services/assetCatalog.ts', adapter: 'src/adapters/asset.ts', api: 'src/api/imagery.ts',
}
const source = Object.fromEntries(await Promise.all(Object.entries(files).map(async ([key, path]) => [key, await read(path)])))
const p4Source = [source.page, source.context, source.row, source.detail, source.fieldData, source.upload].join('\n')
const visibleTemplate = value => value.split('<script')[0].replace(/<[^>]+>/g, ' ').replace(/\{\{[\s\S]*?\}\}/g, ' ')

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const catalog = await vite.ssrLoadModule('/src/presentation/services/assetCatalog.ts')
const assetAdapter = await vite.ssrLoadModule('/src/adapters/asset.ts')

const rawAsset = {
  asset_id: 'asset_rgb_1', farm_id: 'farm_1', field_id: 'field_1', season_id: 'season_1', asset_name: '三号田 RGB', crop: 'rice',
  capture_date: '2026-08-20', sensor_type: 'rgb_uav', file_type: 'geotiff', file_size: 20, file_hash: 'hash', quality_status: 'verified',
  analysis_status: 'not_analyzed', is_duplicate: false, created_at: '', updated_at: '', provenance_status: 'CONFIRMED',
}
const farm = { farm_id: 'farm_1', org_id: 'org_1', farm_name: '示范农场', created_at: '', updated_at: '' }
const field = { field_id: 'field_1', farm_id: 'farm_1', field_name: '三号田', created_at: '', updated_at: '' }
const season = { season_id: 'season_1', farm_id: 'farm_1', field_id: 'field_1', season_name: '2026 水稻季', year: 2026, crop: 'rice', created_at: '', updated_at: '' }
const workspaceAsset = { asset_id: 'asset_rgb_1', asset_name: '三号田 RGB', asset_kind: 'RGB', capture_date: '2026-08-20', sensor_type: 'rgb_uav', status: 'verified', eligibility: 'CANDIDATE', eligibility_reason: '受控服务候选', has_result: false }
const services = {
  listAssets: async () => ({ assets: [rawAsset], total: 1 }), listFarms: async () => [farm], listFields: async () => [field], listSeasons: async () => [season],
  loadWorkspace: async () => ({ farms: [farm], fields: [field], seasons: [season], current_farm: farm, current_field: field, current_season: season, assets: [workspaceAsset], recent_results: [], recent_tasks: [] }),
}

test('1 Data Assets route is real and capability gated', () => { assert.match(source.routes, /path: '\/assets'[\s\S]*requiredCapability: 'can_view_imagery'/) })
test('2 Data route has product-area and persistent Context metadata', () => { assert.match(source.routes, /path: '\/assets'[\s\S]*productArea: 'data'[\s\S]*contextPanel: 'persistent'/) })
test('3 Data remains a stable named route under the My Farms product area', () => {
  assert.match(source.routes, /path: '\/assets'[\s\S]*ROUTE_NAMES\.assets/)
  assert.match(source.navigation, /area === 'production' \|\| area === 'data'[\s\S]*return 'farms'/)
})
test('4 global catalog consumes the canonical authorized asset endpoint', () => { assert.match(source.service, /services\.listAssets\(\{ sort: 'capture_date_desc' \}/); assert.match(source.api, /get<ImageryAssetListResponse>\(withQuery\('\/api\/imagery\/assets'/) })
test('5 authorized catalog keeps verified Farm Field Season provenance', async () => { const result = await catalog.loadAuthorizedAssetCatalog(undefined, services); assert.equal(result.items[0].scopeLabel, '示范农场 · 三号田 · 2026 水稻季'); assert.equal(result.items[0].scopeVerified, true) })
test('6 readiness comes from the controlled Workspace summary', async () => { const result = await catalog.loadAuthorizedAssetCatalog(undefined, services); assert.equal(result.items[0].status, 'ready'); assert.equal(result.items[0].statusLabel, '可用于分析') })
test('7 scope relationship mismatch fails closed', async () => { const result = await catalog.loadAuthorizedAssetCatalog(undefined, { ...services, listFields: async () => [{ ...field, farm_id: 'farm_other' }] }); assert.equal(result.items[0].scopeVerified, false); assert.equal(result.items[0].status, 'needs_attention') })
test('8 readiness enrichment failure is explicit and never marks ready', async () => { const result = await catalog.loadAuthorizedAssetCatalog(undefined, { ...services, loadWorkspace: async () => { throw new Error('down') } }); assert.equal(result.readinessFailureCount, 1); assert.equal(result.items[0].status, 'unavailable'); assert.equal(result.items[0].statusLabel, '就绪状态暂不可用') })
test('9 enrichment concurrency is bounded at four', async () => { let active = 0; let peak = 0; await catalog.settleWithConcurrency([1,2,3,4,5,6,7], 4, async value => { active += 1; peak = Math.max(peak, active); await new Promise(resolve => setTimeout(resolve, 2)); active -= 1; return value }); assert.equal(peak, 4) })
test('10 RGB modality is derived from the real sensor field', () => { assert.equal(assetAdapter.assetModalityLabel('rgb_uav'), 'RGB 正射影像') })
test('11 unknown modality preserves the registered sensor value', () => { assert.equal(assetAdapter.assetModalityLabel('ORG_REGISTERED_SENSOR'), 'ORG_REGISTERED_SENSOR') })
test('12 missing modality is honest and not guessed', () => { assert.equal(assetAdapter.assetModalityLabel(''), '类型未登记') })
test('13 M3M unresolved uses the exact fail-closed user copy', () => { const mapped = assetAdapter.mapCatalogAssetForUser({ ...rawAsset, asset_id: 'm3m', sensor_type: 'm3m_multispectral' }, { farmName: '农场', fieldName: '田块', seasonName: '生产季', verified: true }, { ...workspaceAsset, asset_id: 'm3m', eligibility: 'NOT_ELIGIBLE', eligibility_reason: 'BAND_MAPPING_UNRESOLVED' }); assert.equal(mapped.blocker, '波段对应关系尚未确认，当前不能用于多光谱处方分析。'); assert.equal(mapped.status, 'needs_attention') })
test('14 Field Data and global Data share the same Asset row and detail patterns', () => { assert.match(source.fieldData, /AssetRow/); assert.match(source.fieldData, /AssetDetailPanel/); assert.match(source.page, /AssetRow/); assert.match(source.page, /AssetDetailPanel/) })
test('15 shared asset row exposes one primary row action', () => { assert.equal((source.row.match(/<AppButton\b/g) || []).length, 1) })
test('16 upload is locked to an explicitly confirmed Farm Field Season tuple', () => { assert.match(source.page, /uploadScopeComplete/); assert.match(source.page, /:farm-id="uploadFarmId"[\s\S]*:field-id="uploadFieldId"[\s\S]*:season-id="uploadSeasonId"[\s\S]*context-locked/) })
test('17 upload success does not claim analysis readiness', () => { assert.match(source.upload, /上传不等于分析就绪/); assert.match(source.upload, /这不代表已经满足分析条件/) })
test('18 upload keeps the existing asset registration API', () => { assert.match(source.upload, /uploadImageryAsset/); assert.match(source.api, /postForm<ImageryAssetUploadResponse>\('\/api\/imagery\/assets\/upload'/) })
test('19 Data Context defaults to Data and hides empty Context', () => { assert.match(source.context, /activeTab = ref\('data'\)/); assert.match(source.context, /asset\.value\?\.scopeVerified \? \[\{ id: 'context'/) })
test('20 Data Context validates selected IDs before fetching', () => { assert.match(source.context, /\^\[A-Za-z0-9\._:-\]\{1,160\}\$/); assert.match(source.context, /getImageryAsset\(value/) })
test('21 selected asset direct link fails closed on stale or unauthorized response', () => { assert.match(source.context, /requestEpoch/); assert.match(source.context, /controller\?\.abort\(\)/); assert.match(source.context, /不存在、不在当前授权范围/) })
test('22 catalog composable has abort and epoch stale-response guards', () => { assert.match(source.composable, /requestEpoch/); assert.match(source.composable, /controller\?\.abort\(\)/); assert.match(source.composable, /epoch !== requestEpoch/) })
test('23 filters use only real Farm Field modality readiness and date data', () => { for (const name of ['farmFilter','fieldFilter','modalityFilter','readinessFilter','dateFrom','dateTo']) assert.match(source.composable, new RegExp(name)); assert.doesNotMatch(source.page, /quality score|质量分/) })
test('24 soil boundary and AOI are not forced into imagery or a fake map', () => { assert.match(source.page, /不把它们伪装成影像资产/); assert.match(source.page, /不提供地图预览/); assert.doesNotMatch(source.page, /MapContainer|leaflet|mapbox|ArcGIS/) })
test('25 normal Data presentation exposes no raw technical identifiers', () => { const copy = [source.page, source.row, source.context].map(visibleTemplate).join('\n'); assert.doesNotMatch(copy, /asset_id|farm_id|field_id|season_id|file_hash|storage_path|checksum/i) })
test('26 P4 touched presentation adds no hardcoded colors', () => { assert.doesNotMatch(p4Source, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i) })
test('27 P4 touched presentation has no AppCard or nested Card', () => { assert.equal((p4Source.match(/<AppCard\b/g) || []).length, 0) })
test('28 P4 pages add no arbitrary numeric max width', () => { assert.deepEqual(p4Source.split(/\r?\n/).filter(line => !line.trim().startsWith('@media') && /max-width:\s*\d+px/.test(line)), []) })
test('29 responsive Data patterns cover desktop tablet and mobile breakpoints', () => { assert.match(source.page + source.row, /@media \(max-width: 1023px\)/); assert.match(source.page + source.row + source.upload, /@media \(max-width: 767px\)/) })
test('30 Data interactions retain labels status text focus and live feedback', () => { assert.match(source.row, /aria-label/); assert.match(source.context, /role="tabpanel"/); assert.match(source.upload, /aria-live="polite"/); assert.match(source.detail, /focus-visible/) })
