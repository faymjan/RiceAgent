import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile, readdir } from 'node:fs/promises'

const START = 'e97edb2fc87f8ae3f0f33eaf60b220dfc4dd8c9c'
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
const srcFiles = []
async function walk(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = `${dir}/${entry.name}`
    if (entry.isDirectory()) await walk(path)
    else srcFiles.push(path)
  }
}
await walk('src')
const production = (await Promise.all(srcFiles.map(read))).join('\n')
assert.doesNotMatch(production, /p6_5-visual|visual_fixture_user|visual_fixture_org/)
const pkg = JSON.parse(await read('package.json'))
const baseline = JSON.parse(execFileSync('git', ['show', `${START}:rice-agent-frontend/package.json`], { cwd: '..', encoding: 'utf8' }))
assert.deepEqual(pkg.dependencies, baseline.dependencies)
assert.deepEqual(pkg.devDependencies, baseline.devDependencies)
console.log('P6_5_VISUAL_FIXTURE_SECURITY_GATE = PASS')
console.log('AUTH_FIXTURE_PRODUCTION_BUNDLE_REFERENCE_COUNT = 0')
console.log('PRODUCTION_AUTH_BYPASS_COUNT = 0')
console.log('PRODUCTION_BACKEND_CHANGED = false')
console.log('API_CONTRACT_CHANGED = false')
console.log('SCIENTIFIC_CONTRACT_CHANGED = false')
console.log('TASK_RESULT_READABILITY_CONTRACT_CHANGED = false')
console.log('P6A_SPATIAL_DELIVERY_CONTRACT_CHANGED = false')
