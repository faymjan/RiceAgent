import assert from 'node:assert/strict'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())

const taskStatus = await vite.ssrLoadModule('/src/adapters/taskStatus.ts')
const eligibility = await vite.ssrLoadModule('/src/adapters/eligibility.ts')
const asset = await vite.ssrLoadModule('/src/adapters/asset.ts')
const result = await vite.ssrLoadModule('/src/adapters/result.ts')
const evidence = await vite.ssrLoadModule('/src/adapters/evidence.ts')
const artifact = await vite.ssrLoadModule('/src/adapters/artifact.ts')
const providerHealth = await vite.ssrLoadModule('/src/adapters/providerHealth.ts')
const lifecycle = await vite.ssrLoadModule('/src/adapters/lifecycle.ts')

test('task raw statuses map to semantic execution states without implying result readability', () => {
  for (const raw of ['CREATED', 'QUEUED', 'RUNNING']) {
    assert.equal(taskStatus.mapTaskStatus(raw).status, 'working')
  }
  const succeeded = taskStatus.mapTaskStatus('SUCCEEDED')
  assert.equal(succeeded.status, 'complete')
  assert.equal(succeeded.executionComplete, true)
  assert.equal(succeeded.technicalDetail.rawStatus, 'SUCCEEDED')
  assert.equal(taskStatus.mapTaskStatus('FAILED', 'runtime').status, 'failed')
  assert.equal(taskStatus.mapTaskStatus('SERVICE_UNAVAILABLE').status, 'unavailable')
})

test('eligibility and asset mappings preserve fail-closed user semantics and diagnostics', () => {
  assert.equal(eligibility.mapEligibilityForUser({ code: 'ELIGIBLE' }).status, 'ready')
  assert.equal(eligibility.mapEligibilityForUser({ code: 'NOT_ELIGIBLE' }).status, 'needs_attention')
  assert.equal(eligibility.mapEligibilityForUser({ code: 'BAND_MAPPING_UNRESOLVED' }).status, 'needs_attention')
  assert.equal(eligibility.mapEligibilityForUser({ code: 'SERVICE_UNAVAILABLE' }).status, 'unavailable')
  const mapped = asset.mapAssetStatus({ asset_id: 'asset_1', status: 'RAW', eligibility: 'BAND_MAPPING_UNRESOLVED' })
  assert.equal(mapped.status, 'needs_attention')
  assert.equal(mapped.technicalDetail.rawCode, 'BAND_MAPPING_UNRESOLVED')
  assert.equal(mapped.technicalDetail.rawStatus, 'RAW')
})

test('result adapter delegates readability to the canonical authorized-result gate', () => {
  const matching = {
    task_id: 'task_1',
    status: 'success',
    numeric_result_allowed: true,
    result: { id: 'alg_result_abc123', task_id: 'task_1' },
    result_files: [{ file_id: 'file_1', file_name: 'result.tif' }],
  }
  const mismatched = { ...matching, result: { ...matching.result, task_id: 'task_other' } }

  assert.equal(result.mapResultForUser('task_1', 'SUCCEEDED', null).readable, false)
  assert.equal(result.mapResultForUser('task_1', 'SUCCEEDED', matching).readable, true)
  assert.equal(result.mapResultForUser('task_1', 'RESULT_INGESTED', mismatched).readable, false)
  assert.equal(result.mapResultForUser('task_1', 'RESULT_INGESTED', mismatched).hasArtifacts, false)
})

test('evidence adapter never invents a page for source-level-only provenance', () => {
  const page = evidence.mapEvidenceForUser({ source_title: '农艺手册', citation_capability: 'PAGE_LEVEL', page_start: 12, page_end: 13 })
  assert.equal(page.capability, 'PAGE_LEVEL')
  assert.equal(page.trustedPageStart, 12)

  const sourceOnly = evidence.mapEvidenceForUser({ source_title: '旧知识源', citation_capability: 'SOURCE_LEVEL_ONLY', page_start: 99 })
  assert.equal(sourceOnly.capability, 'SOURCE_LEVEL_ONLY')
  assert.equal(sourceOnly.trustedPageStart, null)
  assert.equal(sourceOnly.trustedPageEnd, null)
})

test('artifact adapter groups presentation without changing download contract fields', () => {
  assert.equal(artifact.mapArtifactForUser({ file_name: 'quicklook.png', file_type: 'preview' }).group, 'preview')
  assert.equal(artifact.mapArtifactForUser({ file_name: 'yield.tif', file_type: 'geotiff' }).group, 'gis')
  assert.equal(artifact.mapArtifactForUser({ file_name: 'metadata.json', file_type: 'json' }).group, 'technical')
  const downloadable = artifact.mapArtifactForUser({ file_id: 'f1', file_name: 'report.pdf', file_type: 'pdf', artifact_role: 'recommended', proxy_download_url: '/api/files/f1' })
  assert.equal(downloadable.group, 'recommended')
  assert.equal(downloadable.downloadable, true)
  assert.equal(artifact.mapArtifactForUser({ file_name: 'machine.zip' }).group, 'technical')
})

test('provider health separates user availability from technical runtime detail', () => {
  const available = providerHealth.mapProviderHealth({ online: true, status: 'HEALTHY', latency_ms: 18 })
  assert.equal(available.status, 'ready')
  assert.equal(available.technicalDetail.detail.latencyMs, 18)
  assert.equal(providerHealth.mapProviderHealth({ online: false, status: 'SERVICE_UNAVAILABLE' }).status, 'unavailable')
  assert.equal(providerHealth.mapProviderHealth({ status: 'UNKNOWN' }).status, 'needs_attention')
})

test('lifecycle adapter preserves invalid history as a needs-attention boundary', () => {
  const complete = lifecycle.mapLifecycleForUser({ status: 'SUCCEEDED', lifecycle_history_status: 'COMPLETE' })
  assert.equal(complete.complete, true)
  const invalid = lifecycle.mapLifecycleForUser({ status: 'SUCCEEDED', lifecycle_history_status: 'INVALID' })
  assert.equal(invalid.status, 'needs_attention')
  assert.equal(invalid.complete, false)
  assert.equal(invalid.technicalDetail.rawCode, 'INVALID')
})
