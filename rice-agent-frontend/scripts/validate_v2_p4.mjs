import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'

const START = '1fb2db33eeacb2418322ee73cdf0be5d221c2715'
const read = file => readFile(file, 'utf8')
const git = args => execFileSync('git', args, { cwd: '..', encoding: 'utf8' })
const changed = git(['diff', '--name-only', START]).split(/\r?\n/).filter(Boolean).map(value => value.replaceAll('\\', '/'))

assert.equal(changed.some(file => file.startsWith('rice-agent-backend/') || file.startsWith('algorithm-service/')), false)
assert.equal(changed.some(file => /(?:migration|alembic|versions)\//i.test(file) || file.endsWith('.sql')), false)
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/stores']).trim(), '')
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/utils/resultReadability.ts']).trim(), '')

const packageNow = JSON.parse(await read('package.json'))
const packageBefore = JSON.parse(git(['show', `${START}:rice-agent-frontend/package.json`]))
assert.deepEqual(packageNow.dependencies, packageBefore.dependencies)
assert.deepEqual(packageNow.devDependencies, packageBefore.devDependencies)
assert.equal(changed.some(file => file.endsWith('package-lock.json')), false)

const routes = await read('src/router/routes.ts')
assert.equal((routes.match(/path: ['"]\/assets['"]/g) || []).length, 1)
assert.match(routes, /path: '\/assets'[\s\S]*requiredCapability: 'can_view_imagery'/)
assert.doesNotMatch(
  routes,
  /path: ['"]\/(?:knowledge|gis|map)['"]/,
)

const p4Files = [
  'src/presentation/pages/assets/AssetsPage.vue', 'src/presentation/components/assets/AssetContextPanel.vue',
  'src/presentation/components/assets/AssetRow.vue', 'src/presentation/components/assets/AssetDetailPanel.vue',
  'src/presentation/components/fields/FieldData.vue', 'src/components/rice-agent/ImageryUploadCenter.vue',
]
const presentation = (await Promise.all(p4Files.map(read))).join('\n')
assert.doesNotMatch(presentation, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
assert.equal((presentation.match(/<AppCard\b/g) || []).length, 0)
assert.deepEqual(presentation.split(/\r?\n/).filter(line => !line.trim().startsWith('@media') && /max-width:\s*\d+px/.test(line)), [])
assert.doesNotMatch(presentation, /mock asset|fake imagery|quality score|hardcoded demo|(?:E|C):\\|\/Users\//i)

console.log('V2_P4_STATIC_VALIDATION = PASS')
console.log('P4_GLOBAL_ASSET_ROUTE = IMPLEMENTED_AUTHORIZED_CATALOG')
console.log('P4_NEW_HARDCODED_COLOR_COUNT = 0')
console.log('P4_NEW_NESTED_CARD_COUNT = 0')
console.log('P4_NEW_ARBITRARY_PAGE_MAX_WIDTH_COUNT = 0')
console.log('P4_BACKEND_CHANGED = false')
console.log('P4_STORE_AUTHORITY_CHANGED = false')
console.log('P4_DEPENDENCY_CHANGED = false')
