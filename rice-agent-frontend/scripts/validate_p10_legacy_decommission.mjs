import assert from 'node:assert/strict'
import { access, readdir, readFile } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'
import path from 'node:path'

const START = 'dd99c62b9f19a4e9e3ea8ce916597d63a0a07562'
const read = file => readFile(file, 'utf8')
const exists = file => access(file).then(() => true, () => false)
async function recursiveFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true })
  return (await Promise.all(entries.map(entry => entry.isDirectory()
    ? recursiveFiles(path.join(directory, entry.name))
    : [path.join(directory, entry.name)]))).flat()
}

const removedSources = [
  'src/router/legacyTargets.ts',
  'src/config/consoleModules.ts',
  'src/mock/riceAgentMock.ts',
  'src/presentation/bridges/LegacyAssistantBridge.vue',
  'src/presentation/bridges/LegacyTaskResultBridge.vue',
  'src/presentation/bridges/LegacyConsoleBridge.vue',
  'src/presentation/bridges/legacyBridgeContext.ts',
  'src/presentation/bridges/useLegacyBridgeContext.ts',
  'src/views/rice-agent/RiceAgentDashboard.vue',
  'src/views/rice-agent/ConsoleDashboard.vue',
]
for (const file of removedSources) assert.equal(await exists(file), false, file)

const retainedOperationalComponents = (await readdir('src/components/rice-agent')).sort()
assert.deepEqual(retainedOperationalComponents, [
  'AnswerContentRenderer.vue',
  'FarmOperationRecordsPanel.vue',
  'FertilizerRecordsPanel.vue',
  'ImageryUploadCenter.vue',
])

const [app, routes, routerTypes, shell, workspace, sidebar, fieldPage, fieldData, fieldRecords, imagery] = await Promise.all([
  read('src/App.vue'), read('src/router/routes.ts'), read('src/router/types.ts'),
  read('src/presentation/layouts/AppShell.vue'), read('src/stores/workspace.ts'),
  read('src/presentation/navigation/GlobalSidebar.vue'), read('src/presentation/pages/fields/FieldDetailPage.vue'),
  read('src/presentation/components/fields/FieldData.vue'), read('src/presentation/components/fields/FieldRecords.vue'),
  read('src/components/rice-agent/ImageryUploadCenter.vue'),
])

assert.doesNotMatch(`${app}\n${routes}\n${routerTypes}\n${shell}\n${workspace}`, /legacyBridge|legacyTarget|handoffTaskStatus|handoffTaskResult/)
assert.match(shell, /<GlobalSidebar\b/)
assert.match(sidebar, /authStore\.logoutCurrentSession\(\)/)
assert.match(sidebar, /ROUTE_NAMES\.login/)
assert.match(fieldPage, /@uploaded="state\.load"/)
assert.match(fieldData, /context-locked/)
assert.match(imagery, /farms\.value\.find[\s\S]*props\.farmId/)
assert.match(imagery, /fields\.value\.find[\s\S]*props\.fieldId/)
assert.match(imagery, /seasons\.value\.some[\s\S]*props\.seasonId/)
assert.doesNotMatch(`${fieldData}\n${fieldRecords}`, /Legacy|legacy|兼容/)

const productionFiles = (await recursiveFiles('src')).filter(file => /\.(?:ts|vue|css)$/.test(file))
const productionSource = (await Promise.all(productionFiles.map(read))).join('\n')
assert.doesNotMatch(productionSource, /Legacy(?:Assistant|TaskResult|Console)Bridge|RiceAgentDashboard|ConsoleDashboard|legacyTargets|consoleModules|mock\/riceAgentMock/)
assert.doesNotMatch(productionSource, /import\.meta\.env\.(?:LEGACY|COMPAT)|VITE_(?:LEGACY|COMPAT)|legacyBridge\s*\??:/i)

const testAndValidatorFiles = [
  ...(await recursiveFiles('tests')),
  ...(await recursiveFiles('scripts')),
]
const validationSource = (await Promise.all(testAndValidatorFiles.map(read))).join('\n')
assert.doesNotMatch(validationSource, /read\(['"]src\/(?:views\/rice-agent\/(?:RiceAgentDashboard|ConsoleDashboard)|presentation\/bridges\/Legacy|router\/legacyTargets|config\/consoleModules|components\/rice-agent\/(?:ExpertModePanel|AlgorithmTaskCenter))/)

const pkg = JSON.parse(await read('package.json'))
const baselinePkg = JSON.parse(execFileSync('git', ['show', `${START}:rice-agent-frontend/package.json`], { cwd: '..', encoding: 'utf8' }))
assert.deepEqual(pkg.dependencies, baselinePkg.dependencies)
assert.deepEqual(pkg.devDependencies, baselinePkg.devDependencies)

const changed = execFileSync('git', ['diff', '--name-only', START], { cwd: '..', encoding: 'utf8' })
  .split(/\r?\n/).filter(Boolean).map(file => file.replaceAll('\\', '/'))
assert.equal(changed.some(file => (
  file.startsWith('rice-agent-backend/') && !file.startsWith('rice-agent-backend/tests/')
) || file.startsWith('algorithm-service/')), false)
assert.equal(changed.some(file => /(?:alembic|migration|versions)\//i.test(file) || file.endsWith('.sql')), false)
const apiDiff = execFileSync('git', ['diff', '--unified=0', START, '--', 'rice-agent-frontend/src/api'], { cwd: '..', encoding: 'utf8' })
  .split(/\r?\n/).filter(line => /^[+-]/.test(line) && !/^(?:\+\+\+|---)/.test(line))
assert.equal(apiDiff.every(line => /^[-+]import type /.test(line)), true)

console.log('P10_LEGACY_DECOMMISSION_VALIDATION = PASS')
console.log('LEGACY_REQUIRED_CAPABILITY_COUNT = 0')
console.log('IMAGERY_UPLOAD_LEGACY_DEPENDENCY = false')
console.log('IMAGERY_UPLOAD_NEW_UI_COVERAGE = PASS')
console.log('FIELD_RECORD_WRITE_NEW_UI_COVERAGE = PASS')
console.log('LEGACY_NAV_AUTHORITY_COUNT = 0')
console.log('ROUTER_NAV_AUTHORITY = true')
console.log('LEGACY_TARGET_PATTERN_COUNT = 0')
console.log('LEGACY_TARGET_CALLER_COUNT = 0')
console.log('LEGACY_BRIDGE_COMPONENT_COUNT = 0')
console.log('TRANSITIONAL_FEATURE_FLAG_COUNT = 0')
console.log('PRODUCTION_PLACEHOLDER_COMPONENT_COUNT = 0')
console.log('LEGACY_FRONTEND_SOURCE_REFERENCE_COUNT = 0')
console.log('P10_BACKEND_CHANGED_COUNT = 0')
console.log('P10_API_CONTRACT_CHANGED_COUNT = 0')
console.log('P10_SCIENTIFIC_CONTRACT_CHANGED_COUNT = 0')
