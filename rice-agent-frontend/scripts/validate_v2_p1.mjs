import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'

const START = '4968344adf26c3f6ed3f0f33c63e83b5d2d7241a'
const read = file => readFile(file, 'utf8')
const git = args => execFileSync('git', args, { cwd: '..', encoding: 'utf8' })

const changed = git(['diff', '--name-only', START]).split(/\r?\n/).filter(Boolean).map(path => path.replaceAll('\\', '/'))
const backendChanged = changed.filter(path => path.startsWith('rice-agent-backend/') || path.startsWith('algorithm-service/'))
assert.deepEqual(backendChanged, [])
assert.equal(changed.some(path => /(?:alembic|migration|versions)\//i.test(path) || path.endsWith('.sql')), false)

const packageNow = JSON.parse(await read('package.json'))
const packageBefore = JSON.parse(git(['show', `${START}:rice-agent-frontend/package.json`]))
assert.deepEqual(packageNow.dependencies, packageBefore.dependencies)
assert.deepEqual(packageNow.devDependencies, packageBefore.devDependencies)
assert.equal(changed.some(path => path.endsWith('package-lock.json')), false)

const apiDiff = git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/api'])
assert.equal(apiDiff.trim(), '')

const routesBefore = git(['show', `${START}:rice-agent-frontend/src/router/routes.ts`])
const routesNow = await read('src/router/routes.ts')
const paths = source => [...source.matchAll(/path: ['"]([^'"]+)['"]/g)].map(match => match[1])
assert.deepEqual(paths(routesNow), paths(routesBefore))
assert.doesNotMatch(routesNow, /path: ['"]\/(?:assets|knowledge)['"]/)

const addedProduction = git([
  'diff', '--unified=0', START, '--', 'rice-agent-frontend/src',
  ':(exclude)rice-agent-frontend/src/design/tokens.css',
]).split(/\r?\n/).filter(line => line.startsWith('+') && !line.startsWith('+++')).join('\n')
assert.doesNotMatch(addedProduction, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
assert.doesNotMatch(addedProduction, /<AppCard[\s\S]*<AppCard/)

const addedPageWidth = git([
  'diff', '--unified=0', START, '--', 'rice-agent-frontend/src/presentation/pages',
]).split(/\r?\n/).filter(line => line.startsWith('+') && !line.startsWith('+++')).join('\n')
const addedPageStyleDeclarations = addedPageWidth.split(/\r?\n/).filter(line => !line.slice(1).trim().startsWith('@media')).join('\n')
assert.doesNotMatch(addedPageStyleDeclarations, /max-width:\s*\d+px/)

const navigation = await read('src/presentation/navigation/navigationModel.ts')
const sidebar = await read('src/presentation/navigation/GlobalSidebar.vue')
const shell = await read('src/presentation/layouts/AppShell.vue')
const tokens = await read('src/design/tokens.css')
assert.match(navigation, /label: '工作台'/)
assert.match(navigation, /label: '生产'/)
assert.match(navigation, /label: '数据'[^\n]*routeName: null[^\n]*implemented: false/)
assert.match(navigation, /label: '分析'/)
assert.match(navigation, /label: '知识'[^\n]*routeName: null[^\n]*implemented: false/)
assert.doesNotMatch(navigation, /key: '(?:expert|admin)'/)
assert.match(sidebar, /hasAccessibleOperationalAdminCapability/)
assert.match(shell, /app-shell__primary[\s\S]*app-shell__context/)
assert.match(tokens, /:root\[data-theme='dark'\] \{[\s\S]*color-scheme: dark;[\s\S]*--v2-color-bg-canvas:[\s\S]*--v2-color-brand-primary:[\s\S]*--v2-color-ai-accent:/)

console.log('V2_P1_STATIC_VALIDATION = PASS')
console.log('P1_NEW_HARDCODED_PRODUCTION_COLOR_COUNT = 0')
console.log('P1_NEW_NESTED_CARD_COUNT = 0')
console.log('P1_NEW_ARBITRARY_PAGE_MAX_WIDTH_COUNT = 0')
console.log('FAKE_DATA_ROUTE_CREATED = false')
console.log('FAKE_KNOWLEDGE_ROUTE_CREATED = false')
console.log('PRODUCTION_BACKEND_CHANGED = false')
console.log('API_CONTRACT_CHANGED = false')
console.log('DATABASE_CHANGED = false')
console.log('DEPENDENCY_CHANGED = false')
console.log('DARK_MODE_BASIC_SANITY = PASS')
