import { createApp } from 'vue'
import '../../src/design/tokens.css'
import '../../src/styles/global.css'
import SpatialResultWorkspace from '../../src/presentation/components/spatial/SpatialResultWorkspace.vue'
import { mapSpatialWorkspace } from '../../src/adapters/spatial'
import type { ResultPresentation } from '../../src/domain/result'

const descriptor = {
  artifact_id: 'rgb_display_cog_ed1870c189111699', result_id: 'alg_result_rgb', artifact_role: 'display_derivative',
  media_type: 'image/tiff; application=geotiff; profile=cloud-optimized', storage_identity: 'fixture_rgb_display_cog_ed1870c189111699',
  authorization_scope: { org_id: 'org_p6a_rgb', farm_id: 'farm_p6a_rgb', field_id: 'field_p6a_rgb', season_id: null, object_bound: true },
  renderability: { renderable: true, checks: { AUTHORIZED: true, RESULT_READABLE: true, ARTIFACT_MEMBERSHIP: true, IDENTITY_BOUND: true, CRS_VERIFIED: true, EXTENT_VERIFIED: true, ROLE_VERIFIED: true, LEGEND_VERIFIED_OR_NOT_REQUIRED: true, TRANSPORT_SUPPORTED: true, PERFORMANCE_SAFE: true, SCIENTIFIC_EQUIVALENCE: true }, reason_codes: [] },
  render_transport: 'COG_RANGE', render_url: '/api/algorithms/tasks/alg_task_rgb/result/files/rgb_display_cog_ed1870c189111699/spatial',
  source_crs: 'EPSG:4326', display_crs: 'EPSG:4326', extent: { min_x: 119.88052259756775, min_y: 33.079253397237096, max_x: 119.88911626426341, max_y: 33.08655637431956 },
  width: 1054, height: 896, geotransform: [0.000008153383961729634, 0, 119.88052259756775, 0, -0.000008150644065244073, 33.08655637431956], nodata: null,
  value_semantics: 'fertilizer_product_rate', unit: 'kg/ha', legend: { source: 'trusted RGB algorithm result metadata', kind: 'CATEGORICAL', unit: 'kg/ha', presentation_palette_separate: true, text_is_authoritative: true, entries: [
    { label: '算法输出 0（非处方等级）', value: 0, unit: 'kg/ha', display_color: '#D7DEE2', semantic_role: 'unclassified_output' },
    { label: '等级1', value: 650.9024047851562, unit: 'kg/ha', display_color: '#38A800', semantic_role: 'prescription_zone' },
    { label: '等级2', value: 674.4279174804688, unit: 'kg/ha', display_color: '#FFFF00', semantic_role: 'prescription_zone' },
    { label: '等级3', value: 697.9534912109375, unit: 'kg/ha', display_color: '#FF0000', semantic_role: 'prescription_zone' },
  ] }, range_capable: true, content_length: 100587, immutable_identity: 'ed1870c189111699e4b56db4e3101ca925f48876e14f3d2b143c8841ae85a630', created_at: '2026-08-21T00:00:00+08:00',
  provenance: { source_metadata: 'real algorithm result_metadata.json', paths_exposed_by_api: false }, scientific_source: { algorithm_id: 'rgb_fertilizer', artifact_id: 'rgb_scientific_a5fd03c7a4a49e61' },
}

const result: ResultPresentation = {
  resultId: 'alg_result_rgb', taskId: 'alg_task_rgb', fieldId: 'field_p6a_rgb', kind: 'fertilizer', spatialType: 'rgb', title: 'RGB 追肥处方', sourceLabel: 'RGB 追肥分析', status: 'complete', statusLabel: '已完成', executionStatusLabel: '执行已完成', readabilityStatusLabel: '成果可读取', fieldLabel: 'P6A 授权田块', seasonLabel: '已确认生产季', summary: '真实 RGB 处方成果已通过空间交付门禁，地图只展示登记的处方等级与剂量。', generatedAt: '2026-08-21T00:00:00+08:00',
  metrics: [{ label: '最低施用量', value: '43.39 kg 商品肥/亩' }, { label: '平均施用量', value: '44.96 kg 商品肥/亩', emphasis: true }, { label: '最高施用量', value: '46.53 kg 商品肥/亩' }],
  dataSources: [{ label: '使用的数据', detail: '真实 RGB 影像' }], evidence: [], artifacts: [], previewArtifact: null, machineArtifact: null, warnings: [], cultivation: null, phenology: null, technicalItems: [],
}

const mode = new URLSearchParams(window.location.search).get('mode')
if (mode === 'multispectral') result.spatialType = 'multispectral'
if (mode === 'satellite') result.spatialType = 'satellite'
if (mode === 'error') descriptor.render_url = '/api/p6_5-test-only-missing-spatial'
const spatial = mode === 'multispectral'
  ? mapSpatialWorkspace('multispectral', [], false)
  : mode === 'satellite'
    ? mapSpatialWorkspace('satellite', [], false)
    : mapSpatialWorkspace('rgb', [descriptor], false)
createApp(SpatialResultWorkspace, { result, spatial, loading: mode === 'loading' }).mount('#app')
