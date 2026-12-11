import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'

const START = '9d5359340f2f46b5f34d81b60a810acaa5009573'
const read = file => readFile(file, 'utf8')
const git = args => execFileSync('git', args, { cwd: '..', encoding: 'utf8' })
const changed = git(['diff', '--name-only', START]).split(/\r?\n/).filter(Boolean).map(value => value.replaceAll('\\', '/'))

assert.equal(changed.some(file => file.startsWith('rice-agent-backend/') || file.startsWith('algorithm-service/')), false)
assert.equal(changed.some(file => /(?:migration|alembic|versions)\//i.test(file) || file.endsWith('.sql')), false)
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/api']).trim(), '')
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/stores']).trim(), '')
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/adapters']).trim(), '')
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/utils/resultReadability.ts']).trim(), '')

const packageNow = JSON.parse(await read('package.json'))
const packageBefore = JSON.parse(git(['show', `${START}:rice-agent-frontend/package.json`]))
assert.deepEqual(packageNow.dependencies, packageBefore.dependencies)
assert.deepEqual(packageNow.devDependencies, packageBefore.devDependencies)
assert.equal(changed.some(file => file.endsWith('package-lock.json')), false)

const routesNow = await read('src/router/routes.ts')
const routesBefore = git(['show', `${START}:rice-agent-frontend/src/router/routes.ts`])
const paths = source => [...source.matchAll(/path: ['"]([^'"]+)['"]/g)].map(match => match[1])
assert.deepEqual(paths(routesNow), paths(routesBefore))
assert.doesNotMatch(routesNow, /path: ['"]\/(?:assets|knowledge|gis|map)['"]/)

const productionFiles = [
  'src/presentation/pages/farms/FarmsPage.vue',
  'src/presentation/components/farms/FarmGroup.vue',
  'src/presentation/components/farms/FieldCard.vue',
  'src/presentation/pages/fields/FieldDetailPage.vue',
  'src/presentation/components/fields/FieldOverview.vue',
  'src/presentation/components/fields/FieldData.vue',
  'src/presentation/components/fields/FieldRecords.vue',
  'src/presentation/components/fields/FieldResults.vue',
]
const production = (await Promise.all(productionFiles.map(read))).join('\n')
const productionWithContext = `${production}\n${await read('src/presentation/components/production/ProductionContextPanel.vue')}`
assert.doesNotMatch(productionWithContext, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
assert.equal((productionWithContext.match(/<AppCard\b/g) || []).length, 0)
assert.doesNotMatch(productionWithContext, /<AppCard[\s\S]{0,800}<AppCard/)
assert.deepEqual(productionWithContext.split(/\r?\n/).filter(line => !line.trim().startsWith('@media') && /max-width:\s*\d+px/.test(line)), [])
assert.doesNotMatch(productionWithContext, /mock farm|fake field|fake season|fake imagery|fake result|hardcoded demo/i)
assert.doesNotMatch(productionWithContext, /(?:E|C):\\|\/Users\/|password\s*=|session[_ -]?secret/i)

const before = productionFiles.map(file => git(['show', `${START}:rice-agent-frontend/${file}`])).join('\n')
const cardBefore = (before.match(/<AppCard\b/g) || []).length
const cardAfter = (production.match(/<AppCard\b/g) || []).length
const borderBefore = (before.match(/\bborder(?:-(?:top|right|bottom|left))?\s*:/g) || []).length
const borderAfter = (production.match(/\bborder(?:-(?:top|right|bottom|left))?\s*:/g) || []).length
assert.equal(cardBefore, 7)
assert.equal(cardAfter, 0)
assert.ok(borderAfter < borderBefore)

console.log('V2_P3_STATIC_VALIDATION = PASS')
console.log(`P3_CARD_COUNT_BEFORE = ${cardBefore}`)
console.log(`P3_CARD_COUNT_AFTER = ${cardAfter}`)
console.log(`P3_BORDER_RULE_COUNT_BEFORE = ${borderBefore}`)
console.log(`P3_BORDER_RULE_COUNT_AFTER = ${borderAfter}`)
console.log('P3_NEW_HARDCODED_PRODUCTION_COLOR_COUNT = 0')
console.log('P3_NEW_NESTED_CARD_COUNT = 0')
console.log('P3_NEW_ARBITRARY_PAGE_MAX_WIDTH_COUNT = 0')
console.log('PRODUCTION_BACKEND_CHANGED = false')
console.log('API_CONTRACT_CHANGED = false')
console.log('CONTEXT_STORE_AUTHORITY_CHANGED = false')
console.log('DEPENDENCY_CHANGED = false')
