import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'

const P6A = '1f7512befe73b4a5b84c7a0bfa3c446741dc9dc6'
const show = path => execFileSync('git', ['show', `${P6A}:rice-agent-frontend/${path}`], { cwd: '..', encoding: 'utf8' })
const pkg = JSON.parse(show('package.json'))
for (const name of ['ol', 'openlayers', 'maplibre-gl', 'leaflet']) assert.equal({ ...pkg.dependencies, ...pkg.devDependencies }[name], undefined)
const frozenDomain = show('src/domain/spatial.ts')
const frozenAdapter = show('src/adapters/spatial.ts')
assert.match(frozenDomain, /RenderableSpatialArtifact/)
assert.doesNotMatch(frozenDomain, /from ['"](?:vue|pinia|vue-router)/)
assert.doesNotMatch(frozenAdapter, /fetch\s*\(|\.tif|\.tiff/i)
assert.match(frozenAdapter, /renderability\.renderable !== true/)
for (const path of ['src/utils/resultReadability.ts', 'src/presentation/services/resultResolution.ts']) {
  assert.equal((await readFile(path, 'utf8')).replaceAll('\r\n', '\n'), show(path).replaceAll('\r\n', '\n'))
}
for (const path of ['rice-agent-backend/app/schemas/spatial_delivery.py', 'rice-agent-backend/app/services/spatial_delivery_service.py']) {
  const current = await readFile(`../${path}`, 'utf8')
  const frozen = execFileSync('git', ['show', `${P6A}:${path}`], { cwd: '..', encoding: 'utf8' })
  assert.equal(current.replaceAll('\r\n', '\n'), frozen.replaceAll('\r\n', '\n'))
}
console.log('P6A_STATIC_VALIDATION = PASS')
console.log('P6A_SPATIAL_DELIVERY_CONTRACT_CHANGED = false')
console.log('RESULT_READABILITY_CONTRACT_CHANGED = false')
console.log('EXISTING_RESULT_RESOLVER_BEHAVIOR_CHANGED = false')
