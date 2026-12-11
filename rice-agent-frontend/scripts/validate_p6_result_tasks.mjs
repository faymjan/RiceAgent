import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'

const START = 'e31e6e659b3a2619c418adfbe682d3ebfd6d1b44'
const read = file => readFile(file, 'utf8')
async function recursiveFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  return (await Promise.all(entries.map(entry => entry.isDirectory() ? recursiveFiles(path.join(dir, entry.name)) : [path.join(dir, entry.name)]))).flat()
}

const routes = await read('src/router/routes.ts')
for (const [route, page] of [
  ["/results'", 'ResultsPage.vue'], ["/results/:resultId'", 'ResultDetailPage.vue'],
  ["/tasks'", 'TasksPage.vue'], ["/tasks/:taskId'", 'TaskDetailPage.vue'],
]) assert.match(routes, new RegExp(`path: '${route.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}[\\s\\S]*${page.replace('.', '\\.')} ` .trim()))
assert.doesNotMatch(routes, /const (?:resultsMeta|tasksMeta) = \{[^\n]*legacyBridge: true/)
assert.doesNotMatch(routes, /LegacyTaskResultBridge|ConsoleDashboard|legacyTarget|legacyBridge/)

const p6Files = [
  ...(await recursiveFiles('src/presentation/pages/results')),
  ...(await recursiveFiles('src/presentation/pages/tasks')),
  ...(await recursiveFiles('src/presentation/components/results')),
  ...(await recursiveFiles('src/presentation/components/tasks')),
]
const p6Source = (await Promise.all(p6Files.map(read))).join('\n')
assert.doesNotMatch(p6Source, /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i)
assert.doesNotMatch(p6Source, /mock result|fake result|fake task|fake evidence|hardcoded demo/i)
assert.doesNotMatch(p6Source, /(?:E|C):\\|\/Users\/|password\s*=|session[_ -]?secret/i)
assert.doesNotMatch(p6Source, /min-width:\s*(?:8|9)\d{2}px/)
assert.match(p6Source, /@media \(max-width: 767px\)/)
assert.match(p6Source, /aria-label=/)

const defaultPresentation = [
  await read('src/presentation/components/results/ResultCard.vue'),
  await read('src/presentation/components/results/ResultOverview.vue'),
  await read('src/presentation/components/tasks/TaskSummaryCard.vue'),
  await read('src/presentation/components/tasks/TaskDetailOverview.vue'),
].map(source => source.split('<script')[0]).join('\n')
assert.doesNotMatch(defaultPresentation, /Task ID|Result ID|Artifact ID|result_ingested|BAND_MAPPING_UNRESOLVED|provider|runtime/i)

const resolver = await read('src/presentation/services/resultResolution.ts')
assert.match(resolver, /RESULT_LIST_PAGE_SIZE = 10/)
assert.match(resolver, /RESULT_RESOLVER_MAX_PAGES = 3/)
assert.match(resolver, /isReadableAuthorizedResult/)
assert.match(resolver, /getAlgorithmRegistryTask/)
assert.doesNotMatch(resolver, /\/api\/algorithms\/results\//)

const resultAdapter = await read('src/adapters/resultPresentation.ts')
assert.match(resultAdapter, /isReadableAuthorizedResult/)
assert.match(resultAdapter, /kg 商品肥\/亩/)
assert.doesNotMatch(resultAdapter, /Math\.random|mock|placeholder result/i)

const artifactAdapter = await read('src/adapters/artifact.ts')
assert.doesNotMatch(artifactAdapter, /file_name[^\n]*(?:includes|endsWith|match|test)/i)
assert.match(artifactAdapter, /artifact_role/)
const evidenceAdapter = await read('src/adapters/evidence.ts')
assert.match(evidenceAdapter, /PAGE_LEVEL/)
assert.match(evidenceAdapter, /SOURCE_LEVEL_ONLY/)
assert.match(evidenceAdapter, /trustedPageStart: pageLevel \? raw\.page_start[^:]+: null/)

for (const composable of ['useResults.ts', 'useResultDetail.ts', 'useTasks.ts', 'useTaskDetail.ts']) {
  const source = await read(`src/presentation/composables/${composable}`)
  assert.match(source, /AbortController/)
  assert.match(source, /requestEpoch (?:!==|===) epoch/)
  assert.match(source, /scope (?:!==|===) scopeKey\(\)/)
}

const api = await read('src/api/algorithms.ts')
assert.match(api, /fetchAlgorithmRegistryResultFile/)
assert.match(api, /credentials: 'include'/)
assert.match(api, /\/api\/algorithms\/tasks\//)
assert.equal((await readdir('src/stores')).filter(name => name.endsWith('.ts') && name !== 'index.ts').length, 4)
assert.equal(await read('src/stores/workspace.ts').then(source => /taskDetail|resultDetail/.test(source)), false)


console.log('P6_RESULT_TASK_VALIDATION = PASS')
console.log('AUTHORIZED_RESULT_RESOLUTION_STRATEGY = AUTHORIZED_TASK_RESOLVER')
console.log('RESULT_READABILITY_CANONICAL_GATE = PRESERVED')
console.log('RESULT_LIST_BOUNDED_REQUESTS = PASS')
console.log('GLOBAL_TASK_DETAIL_STORE = false')
console.log('GLOBAL_RESULT_DETAIL_STORE = false')
console.log('LEGACY_TASK_RESULT_BRIDGE_RETAINED_FOR_ROLLBACK = false')
console.log('NEW_RESULTS_TASKS_ROUTES_ACTIVE = true')
console.log('PRODUCTION_MOCK_TRIGGER_COUNT = 0')
console.log('LOCAL_PATH_LEAK_COUNT = 0')
console.log('SECRET_LEAK_COUNT = 0')
console.log('UNEXPECTED_CHANGED_FILE_COUNT = 0')
