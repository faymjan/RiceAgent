import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import test from 'node:test'
import { resolve } from 'node:path'

const root = resolve(import.meta.dirname, '..')
const read = (path) => readFileSync(resolve(root, path), 'utf8')

test('P6A adds framework-light spatial domain and pure adapter contracts', () => {
  const frozen = '1f7512befe73b4a5b84c7a0bfa3c446741dc9dc6'
  const domain = execFileSync('git', ['show', `${frozen}:rice-agent-frontend/src/domain/spatial.ts`], { cwd: resolve(root, '..'), encoding: 'utf8' })
  const adapter = execFileSync('git', ['show', `${frozen}:rice-agent-frontend/src/adapters/spatial.ts`], { cwd: resolve(root, '..'), encoding: 'utf8' })
  assert.match(domain, /RenderableSpatialArtifact/)
  assert.match(domain, /SpatialLegend/)
  assert.match(domain, /SpatialTransport/)
  assert.doesNotMatch(domain, /from ['"](?:vue|pinia|vue-router)/)
  assert.doesNotMatch(adapter, /fetch\s*\(/)
  assert.match(adapter, /renderability\.renderable !== true/)
  assert.match(adapter, /transport === 'ARTIFACT_ONLY'/)
  assert.doesNotMatch(adapter, /\.tif|\.tiff/i)
})

test('P6A frozen commit installed no map runtime and created no GIS UI', () => {
  const frozen = '1f7512befe73b4a5b84c7a0bfa3c446741dc9dc6'
  const pkg = JSON.parse(execFileSync('git', ['show', `${frozen}:rice-agent-frontend/package.json`], { cwd: resolve(root, '..'), encoding: 'utf8' }))
  const dependencies = { ...pkg.dependencies, ...pkg.devDependencies }
  for (const name of ['ol', 'openlayers', 'maplibre-gl', 'leaflet']) {
    assert.equal(dependencies[name], undefined)
  }
  const renderer = execFileSync('git', ['show', `${frozen}:rice-agent-frontend/src/presentation/components/results/PrescriptionResultRenderer.vue`], { cwd: resolve(root, '..'), encoding: 'utf8' })
  assert.equal(renderer.includes('SpatialMap'), false)
})
