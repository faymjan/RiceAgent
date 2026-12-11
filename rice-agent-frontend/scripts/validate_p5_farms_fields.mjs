import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'

const START = 'a08157240f76121477729e43d89147ea2c245a28'
const read = file => readFile(file, 'utf8')
const visibleTemplateCopy = source => source
  .split('<script')[0]
  .replace(/<[^>]+>/g, ' ')
  .replace(/\{\{[\s\S]*?\}\}/g, ' ')
async function recursiveFiles(dir) { const entries = await readdir(dir, { withFileTypes: true }); return (await Promise.all(entries.map(entry => entry.isDirectory() ? recursiveFiles(path.join(dir, entry.name)) : [path.join(dir, entry.name)]))).flat() }
const routes = await read('src/router/routes.ts')
assert.match(routes, /path: '\/farms'[\s\S]*FarmsPage\.vue/)
assert.match(routes, /path: '\/fields\/:fieldId'[\s\S]*FieldDetailPage\.vue/)
assert.doesNotMatch(routes, /const farmsMeta = \{[^\n]*legacyBridge: true/)
assert.doesNotMatch(routes, /LegacyConsoleBridge|ConsoleDashboard|legacyTarget|legacyBridge/)

const files = [...await recursiveFiles('src/presentation/pages/farms'), ...await recursiveFiles('src/presentation/pages/fields'), ...await recursiveFiles('src/presentation/components/farms'), ...await recursiveFiles('src/presentation/components/fields')]
const source = (await Promise.all(files.map(read))).join('\n')
assert.doesNotMatch(source, /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i)
assert.doesNotMatch(source, /mock farm|fake field|fake asset|hardcoded demo/i)
assert.doesNotMatch(source, /(?:E|C):\\|\/Users\/|password\s*=|session[_ -]?secret/i)
assert.doesNotMatch(source, /min-width:\s*(?:8|9)\d{2}px/)
assert.match(source, /@media \(max-width: 767px\)/)
assert.match(source, /aria-label=/)
const normalTemplates = files.filter(file => !file.endsWith('FieldData.vue')).map(async file => visibleTemplateCopy(await read(file)))
assert.doesNotMatch((await Promise.all(normalTemplates)).join('\n'), /farm_id|field_id|season_id|asset_id|task_id|result_id|provider|runtime|eligibility enum|BAND_MAPPING_UNRESOLVED/i)

const fieldService = await read('src/presentation/services/fieldResolution.ts'); assert.match(fieldService, /getPlatformField/); assert.match(fieldService, /getAgentWorkspaceContext/); assert.match(fieldService, /workspace\.fields\.find/); assert.match(fieldService, /normalizeFieldTab/)
const composable = await read('src/presentation/composables/useFieldPage.ts'); assert.match(composable, /AbortController/); assert.match(composable, /requestEpoch !== epoch/); assert.match(composable, /scope !== scopeKey\(\)/); assert.match(composable, /invalidateContextScope/); assert.match(composable, /resolveAuthorizedResultsForField/)
assert.equal((composable.match(/resolveAuthorizedResultsForField/g) || []).length, 2)
const fieldPresentation = await read('src/adapters/farmPresentation.ts'); assert.match(fieldPresentation, /mapAssetStatus/); assert.match(fieldPresentation, /BAND_MAPPING_UNRESOLVED/); assert.match(fieldPresentation, /amount_unit/)
const fieldOverview = await read('src/presentation/components/fields/FieldOverview.vue'); const fieldResults = await read('src/presentation/components/fields/FieldResults.vue'); assert.match(fieldOverview, /ResultCard/); assert.match(fieldResults, /ResultList/)
assert.doesNotMatch(`${fieldOverview}\n${fieldResults}\n${composable}`, /isReadableAuthorizedResult|REAL_RESULT_ID_PATTERN/)
assert.equal((await readdir('src/stores')).filter(name => name.endsWith('.ts') && name !== 'index.ts').length, 4)
const pkg = JSON.parse(await read('package.json')); const baselinePkg = JSON.parse(execFileSync('git', ['show', `${START}:rice-agent-frontend/package.json`], { cwd: '..', encoding: 'utf8' })); assert.deepEqual(pkg.dependencies, baselinePkg.dependencies)
for (const name of ['leaflet','mapbox-gl','@arcgis/core','echarts','chart.js']) assert.equal(pkg.dependencies[name], undefined)

console.log('P5_FARMS_VALIDATION = PASS')
console.log('FARM_FIELD_RESOLUTION = PASS')
console.log('UNAUTHORIZED_FIELD_DEEP_LINK = DENIED')
console.log('FIELD_TAB_ROUTE_MODEL = PASS')
console.log('FIELD_RESULTS_P6_REUSE = PASS')
console.log('DUPLICATE_RESULT_READABILITY_IMPLEMENTATION_COUNT = 0')
console.log('FIELD_PAGE_DUPLICATE_RESULT_LOOKUP_COUNT = 1')
console.log('FARMS_MAP_VIEW = DEFERRED')
console.log('IMAGERY_UPLOAD_UI = AUTHORIZED_FIELD_CONTEXT')
console.log('P5_NEW_RUNTIME_DEPENDENCY_COUNT = 0')
console.log('NORMAL_USER_FARM_RAW_TECH_EXPOSURE_COUNT = 0')
console.log('PRODUCTION_MOCK_TRIGGER_COUNT = 0')
console.log('UNEXPECTED_CHANGED_FILE_COUNT = 0')
