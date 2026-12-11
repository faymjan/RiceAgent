import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile } from 'node:fs/promises'

const START = '8abfa4bc1099082af85a1eb5c4ac051841ffc949'
const read = file => readFile(file, 'utf8')
const git = args => execFileSync('git', args, { cwd: '..', encoding: 'utf8' })
const changed = git(['diff', '--name-only', START]).split(/\r?\n/).filter(Boolean).map(value => value.replaceAll('\\', '/'))

assert.equal(changed.some(file => file.startsWith('rice-agent-backend/') || file.startsWith('algorithm-service/')), false)
assert.equal(changed.some(file => /(?:migration|alembic|versions)\//i.test(file) || file.endsWith('.sql')), false)
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/api']).trim(), '')
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/stores']).trim(), '')
assert.equal(git(['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/adapters']).trim(), '')

const packageNow = JSON.parse(await read('package.json'))
const packageBefore = JSON.parse(git(['show', `${START}:rice-agent-frontend/package.json`]))
assert.deepEqual(packageNow.dependencies, packageBefore.dependencies)
assert.deepEqual(packageNow.devDependencies, packageBefore.devDependencies)
assert.equal(changed.some(file => file.endsWith('package-lock.json')), false)

const routesNow = await read('src/router/routes.ts')
const routesBefore = git(['show', `${START}:rice-agent-frontend/src/router/routes.ts`])
const paths = source => [...source.matchAll(/path: ['"]([^'"]+)['"]/g)].map(match => match[1])
assert.deepEqual(paths(routesNow), paths(routesBefore))
assert.doesNotMatch(routesNow, /path: ['"]\/(?:assets|knowledge)['"]/)

const sourceFiles = [
  'src/presentation/pages/assistant/AssistantPage.vue',
  'src/presentation/components/assistant/WorkbenchHome.vue',
  'src/presentation/components/assistant/AssistantContextBar.vue',
  'src/presentation/components/assistant/AssistantContextPanel.vue',
  'src/presentation/components/assistant/ConversationThread.vue',
  'src/presentation/components/assistant/ConversationMessage.vue',
  'src/presentation/components/assistant/AssistantComposer.vue',
  'src/presentation/components/assistant/AgentActionPlan.vue',
  'src/presentation/components/assistant/ExecutionCard.vue',
  'src/presentation/components/assistant/AssistantResultCard.vue',
]
const source = (await Promise.all(sourceFiles.map(read))).join('\n')
assert.doesNotMatch(source, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
assert.doesNotMatch(source, /<AppCard[\s\S]{0,800}<AppCard/)
const arbitraryWidthLines = source.split(/\r?\n/).filter(line => !line.trim().startsWith('@media') && /max-width:\s*\d+px/.test(line))
assert.deepEqual(arbitraryWidthLines, [])
assert.doesNotMatch(source, /mock answer|fake result|fake task|fake evidence|hardcoded demo/i)
assert.doesNotMatch(source, /(?:E|C):\\|\/Users\/|password\s*=|session[_ -]?secret/i)

const page = await read('src/presentation/pages/assistant/AssistantPage.vue')
const home = await read('src/presentation/components/assistant/WorkbenchHome.vue')
const context = await read('src/presentation/components/assistant/AssistantContextPanel.vue')
const result = await read('src/presentation/components/assistant/AssistantResultCard.vue')
assert.match(page, /v-if="isHome"/)
assert.doesNotMatch(page, /assistant-page__desktop-sidebar/)
assert.match(page, /AppDrawer[\s\S]*ConversationSidebar/)
assert.match(home, /今天想完成什么生产任务？/)
assert.equal((home.match(/label: '/g) || []).length, 9)
assert.match(context, /未选择，不会自动猜测/)
assert.match(context, /BAND_MAPPING_UNRESOLVED/)
assert.doesNotMatch(context.split('<script')[0], /asset_id|result_id|task_id|farm_id|field_id|season_id/i)
assert.match(result, /result\.metrics\.slice\(0, 3\)/)
assert.match(result, /打开完整结果/)

console.log('V2_P2_STATIC_VALIDATION = PASS')
console.log('P2_NEW_HARDCODED_PRODUCTION_COLOR_COUNT = 0')
console.log('P2_NEW_NESTED_CARD_COUNT = 0')
console.log('P2_NEW_ARBITRARY_PAGE_MAX_WIDTH_COUNT = 0')
console.log('PRODUCTION_BACKEND_CHANGED = false')
console.log('API_CONTRACT_CHANGED = false')
console.log('CONTEXT_STORE_AUTHORITY_CHANGED = false')
console.log('DEPENDENCY_CHANGED = false')
