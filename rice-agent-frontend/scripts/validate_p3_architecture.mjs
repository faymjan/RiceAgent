import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'

const read = (file) => readFile(file, 'utf8')
const tsFiles = async (dir) => (await readdir(dir, { withFileTypes: true }))
  .filter((entry) => entry.isFile() && entry.name.endsWith('.ts'))
  .map((entry) => path.join(dir, entry.name))

const pkg = JSON.parse(await read('package.json'))
assert.equal(pkg.dependencies.pinia, '2.2.4')
assert.equal(pkg.dependencies['vue-router'], '4.5.1')
assert.equal(pkg.dependencies['@lucide/vue'], '1.33.0')
assert.equal(pkg.dependencies.vue, '^3.4.21')
assert.equal(pkg.devDependencies.vite, '^5.2.0')
assert.equal(pkg.devDependencies.typescript, '^5.4.0')
assert.equal(Object.keys(pkg.dependencies).filter((name) => name.includes('persist')).length, 0)

const storeFiles = await tsFiles('src/stores')
const coreStoreFiles = storeFiles.filter((file) => !file.endsWith(`${path.sep}index.ts`))
assert.deepEqual(coreStoreFiles.map((file) => path.basename(file)).sort(), ['auth.ts', 'context.ts', 'conversation.ts', 'workspace.ts'])
const storeSource = await Promise.all(coreStoreFiles.map(read))
assert.equal(storeSource.reduce((count, source) => count + (source.match(/defineStore\(/g)?.length ?? 0), 0), 4)
assert.equal(storeSource.some((source) => /pinia-plugin|persistedstate/i.test(source)), false)

const domainFiles = await tsFiles('src/domain')
const domainNames = domainFiles.map((file) => path.basename(file))
for (const required of ['artifact.ts', 'asset.ts', 'auth.ts', 'context.ts', 'conversation.ts', 'evidence.ts', 'result.ts', 'status.ts']) assert.ok(domainNames.includes(required))
for (const file of domainFiles) {
  const source = await read(file)
  assert.doesNotMatch(source, /from\s+['"](?:vue|pinia|vue-router)|@\/api\/|\bfetch\s*\(|localStorage/, file)
}

const adapterFiles = await tsFiles('src/adapters')
const adapterNames = adapterFiles.map((file) => path.basename(file))
for (const required of ['artifact.ts', 'asset.ts', 'auth.ts', 'eligibility.ts', 'evidence.ts', 'lifecycle.ts', 'providerHealth.ts', 'result.ts', 'taskStatus.ts']) assert.ok(adapterNames.includes(required))
for (const file of adapterFiles) {
  const source = await read(file)
  assert.doesNotMatch(source, /\bfetch\s*\(|localStorage|from\s+['"](?:vue|pinia|vue-router)/, file)
}

const [main, app, boundary, authStore, workspaceStore, routeSync] = await Promise.all([
  read('src/main.ts'), read('src/App.vue'), read('src/presentation/pages/system/RouteAccessBoundary.vue'),
  read('src/stores/auth.ts'), read('src/stores/workspace.ts'), read('src/presentation/composables/useRouteStateSync.ts'),
])
assert.match(main, /createApp\(App\)\.use\(pinia\)\.use\(router\)\.mount/)
assert.match(app, /useAuthStore\(\)/)
assert.doesNotMatch(app, /getBackendAuthContext|const\s+(?:authStatus|currentUser|authContext)\s*=\s*ref/)
assert.match(boundary, /useAuthStore\(\)/)
assert.doesNotMatch(boundary, /getBackendAuthContext/)
assert.match(authStore, /const defaultServices:[\s\S]*getContext: getBackendAuthContext/)
assert.doesNotMatch(authStore, /getBackendAuthContext\s*\(/)
assert.doesNotMatch(workspaceStore, /\b(?:taskDetail|resultDetail|selectedTask|selectedResult)\b/)
assert.match(routeSync, /selectConversationFromRoute/)
assert.match(routeSync, /setRequestedFieldIntent/)

assert.doesNotMatch(app, /legacyBridge|legacyTarget|provide\(/)

console.log('P3_STATIC_ARCHITECTURE_VALIDATION = PASS')
console.log('STORE_COUNT = 4')
console.log('PINIA_PLUGIN_COUNT = 0')
console.log('AUTH_STATE_AUTHORITY_COUNT = 1')
console.log('DOMAIN_LAYER_VALIDATION = PASS')
console.log('ADAPTER_LAYER_VALIDATION = PASS')
console.log('GLOBAL_TASK_DETAIL_STORE = false')
console.log('GLOBAL_RESULT_DETAIL_STORE = false')
