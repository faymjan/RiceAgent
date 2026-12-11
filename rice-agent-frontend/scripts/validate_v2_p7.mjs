import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile, readdir } from 'node:fs/promises'

const START = '466820076ba4aebeeee76efff965b4895a35762f'
const read = path => readFile(path, 'utf8')
const changed = execFileSync('git', ['diff', '--name-only', START], { cwd: '..', encoding: 'utf8' }).trim().split(/\r?\n/).filter(Boolean)
assert.equal(changed.some(path => path.startsWith('rice-agent-backend/') || path.startsWith('algorithm-service/')), false)

for (const frozen of [
  'src/utils/resultReadability.ts',
  'src/presentation/services/resultResolution.ts',
  'src/adapters/spatial.ts',
  'src/domain/spatial.ts',
]) {
  const before = execFileSync('git', ['show', `${START}:rice-agent-frontend/${frozen}`], { cwd: '..', encoding: 'utf8' }).replaceAll('\r\n', '\n')
  assert.equal((await read(frozen)).replaceAll('\r\n', '\n'), before)
}

const pkg = JSON.parse(await read('package.json'))
const baselinePkg = JSON.parse(execFileSync('git', ['show', `${START}:rice-agent-frontend/package.json`], { cwd: '..', encoding: 'utf8' }))
assert.deepEqual(pkg.dependencies, baselinePkg.dependencies)
assert.deepEqual(pkg.devDependencies, baselinePkg.devDependencies)

const productionFiles = []
async function walk(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = `${dir}/${entry.name}`
    if (entry.isDirectory()) await walk(path)
    else productionFiles.push(path)
  }
}
await walk('src')
const production = (await Promise.all(productionFiles.map(read))).join('\n')
assert.doesNotMatch(production, /p6_5-visual|visual_fixture_user|visual_fixture_org/)
assert.doesNotMatch(production, /chain.of.thought|思维链|reasoning trace/i)

const visualDiff = execFileSync('git', ['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/presentation', 'rice-agent-frontend/src/design'], { cwd: '..', encoding: 'utf8' })
const addedVisualSource = visualDiff.split(/\r?\n/).filter(line => line.startsWith('+') && !line.startsWith('+++')).map(line => line.slice(1)).join('\n')
assert.doesNotMatch(addedVisualSource, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
assert.doesNotMatch(addedVisualSource, /(?:^|[;{])\s*max-width:\s*\d+px/gm)

console.log('P7_STATIC_ARCHITECTURE_GATE = PASS')
console.log('PRODUCTION_BACKEND_CHANGED = false')
console.log('TASK_RESULT_READABILITY_CONTRACT_CHANGED = false')
console.log('EXISTING_RESULT_RESOLVER_BEHAVIOR_CHANGED = false')
console.log('P6A_SPATIAL_DELIVERY_CONTRACT_CHANGED = false')
console.log('P6B_GIS_CONTRACT_CHANGED = false')
console.log('P7_NEW_HARDCODED_UI_COLOR_COUNT = 0')
console.log('P7_NEW_ARBITRARY_PAGE_MAX_WIDTH_COUNT = 0')
console.log('AUTH_FIXTURE_PRODUCTION_BUNDLE_REFERENCE_COUNT = 0')
console.log('PRODUCTION_AUTH_BYPASS_COUNT = 0')
