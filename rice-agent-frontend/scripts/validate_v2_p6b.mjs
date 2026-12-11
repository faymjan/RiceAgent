import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile, readdir } from 'node:fs/promises'

const START = '1f7512befe73b4a5b84c7a0bfa3c446741dc9dc6'
const read = path => readFile(path, 'utf8')
const pkg = JSON.parse(await read('package.json'))
const baseline = JSON.parse(execFileSync('git', ['show', `${START}:rice-agent-frontend/package.json`], { cwd: '..', encoding: 'utf8' }))
assert.equal(pkg.dependencies.ol, '10.10.0')
const directChanges = new Set([...Object.keys(pkg.dependencies), ...Object.keys(baseline.dependencies)].filter(key => pkg.dependencies[key] !== baseline.dependencies[key]))
assert.deepEqual([...directChanges], ['ol'])
assert.deepEqual(pkg.devDependencies, baseline.devDependencies)
for (const name of ['maplibre-gl', 'leaflet', 'openlayers']) assert.equal(pkg.dependencies[name], undefined)

for (const path of ['rice-agent-backend', 'algorithm-service']) {
  const changed = execFileSync('git', ['diff', '--name-only', START, '--', path], { cwd: '..', encoding: 'utf8' }).trim()
  assert.equal(changed, '')
}
for (const path of ['src/utils/resultReadability.ts', 'src/presentation/services/resultResolution.ts']) {
  const frozen = execFileSync('git', ['show', `${START}:rice-agent-frontend/${path}`], { cwd: '..', encoding: 'utf8' })
  assert.equal((await read(path)).replaceAll('\r\n', '\n'), frozen.replaceAll('\r\n', '\n'))
}
const spatialFiles = (await readdir('src/presentation/components/spatial')).filter(file => file.endsWith('.vue'))
assert.equal(spatialFiles.length, 6)
const sfc = (await Promise.all(spatialFiles.map(file => read(`src/presentation/components/spatial/${file}`)))).join('\n')
assert.doesNotMatch(sfc, /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i)
assert.doesNotMatch(sfc, /AppCard|\.app-card/)
assert.doesNotMatch(sfc, /MapLibre|Leaflet|new\s+TileLayer|\bOSM\b/)
const map = await read('src/presentation/components/spatial/GisMap.vue')
assert.match(map, /sourceOptions: \{ credentials: 'include', maxRanges: 0, allowFullFile: false \}/)
assert.match(map, /layers: \[nextLayer\]/)
assert.match(map, /normalize: false/)
assert.match(map, /interpolate: false/)
const adapter = await read('src/adapters/spatial.ts')
assert.doesNotMatch(adapter, /\.tif|\.tiff|filename/i)
assert.match(adapter, /M3M_BAND_UNRESOLVED/)
assert.match(adapter, /SATELLITE_FIXTURE_UNAVAILABLE/)
console.log('P6B_STATIC_VALIDATION = PASS')
console.log('SELECTED_MAP_RUNTIME = OpenLayers')
console.log('MAP_RUNTIME_PACKAGE = ol@10.10.0')
console.log('P6B_NEW_COMPONENT_COUNT = 6')
console.log('PRODUCTION_BACKEND_CHANGED = false')
console.log('TASK_RESULT_READABILITY_CONTRACT_CHANGED = false')
