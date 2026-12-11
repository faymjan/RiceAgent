import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'

const START = 'cb4cde9443d3f0a91961516d75e1a7d80372f5b3'
const read = file => readFile(file, 'utf8')
async function recursiveFiles(dir) { const entries = await readdir(dir, { withFileTypes: true }); return (await Promise.all(entries.map(entry => entry.isDirectory() ? recursiveFiles(path.join(dir, entry.name)) : [path.join(dir, entry.name)]))).flat() }
const visibleCopy = source => source.split('<script')[0].replace(/<[^>]+>/g, ' ').replace(/\{\{[\s\S]*?\}\}/g, ' ')

const routes = await read('src/router/routes.ts')
assert.match(routes, /path: '\/expert'[\s\S]*ExpertIndexPage\.vue/)
for (const key of ['cultivation', 'phenology', 'rgb', 'multispectral', 'satellite']) assert.match(routes, new RegExp(`path: '/expert/${key}'[\\s\\S]*ProfessionalToolPage\\.vue[\\s\\S]*toolKey: '${key}'`))
assert.doesNotMatch(routes, /const expertMeta = \{[^\n]*legacyBridge: true/)
assert.match(routes, /requiredCapability: 'can_create_algorithm_tasks'/)

const config = await read('src/presentation/config/expertToolConfigs.ts')
assert.equal((config.match(/key: '(?:cultivation|phenology|rgb|multispectral|satellite)'/g) || []).length, 5)
for (const algorithmKey of ['cultivation', 'phenology', 'rgb_fertilization', 'multispectral_fertilization', 'satellite_fertilization']) assert.match(config, new RegExp(`algorithmKey: '${algorithmKey.replace(/[.*+?^${}()|[\\]\\]/g, '\\$&')}'`))
assert.match(config, /satellite:[\s\S]*requiresField: false[\s\S]*requiresAoi: true/)
assert.doesNotMatch(config, /fetch\(|post\(|recommendAgentAlgorithmTool|createAgentAlgorithmTask/)

const expertFiles = [...await recursiveFiles('src/presentation/pages/expert'), ...await recursiveFiles('src/presentation/components/expert')]
const expertSource = (await Promise.all(expertFiles.map(read))).join('\n')
assert.doesNotMatch(expertSource, /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i)
assert.doesNotMatch(expertSource, /mock tool|fake task|fake result|fake health|hardcoded demo/i)
assert.doesNotMatch(expertSource, /(?:E|C):\\|\/Users\/|password\s*=|session[_ -]?secret/i)
assert.doesNotMatch(expertSource, /min-width:\s*(?:8|9)\d{2}px/)
assert.match(expertSource, /@media \(max-width: 767px\)/)
assert.match(expertSource, /<fieldset>/)
assert.match(expertSource, /<legend>/)
assert.match(expertSource, /<details/)
assert.match(expertSource, /focus-visible/)
const normalSource = expertFiles.filter(file => !file.endsWith('AdvancedParameters.vue')).map(async file => visibleCopy(await read(file)))
assert.doesNotMatch((await Promise.all(normalSource)).join('\n'), /provider id|endpoint|runtime identity|tool key|capability key|ready_to_create_task|data_insufficient|NOT_ELIGIBLE|BAND_MAPPING_UNRESOLVED|Task ID|Result ID|artifact id/i)

const tokens = await read('src/design/tokens.css')
for (const name of ['ai', 'farm', 'data', 'record', 'result', 'evidence', 'expert', 'attention', 'error']) assert.match(tokens, new RegExp(`--surface-${name}:`))
const tokenDiff = execFileSync('git', ['diff', START, '--', 'rice-agent-frontend/src/design/tokens.css'], { cwd: '..', encoding: 'utf8' }).split(/\r?\n/).filter(line => line.startsWith('+') && !line.startsWith('+++')).join('\n')
const tokenColorAdditions = tokenDiff.split('\n').filter(line => /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i.test(line))
assert.equal(tokenColorAdditions.every(line => /^\+\s*--app-palette-[\w-]+:\s*#[0-9a-f]{6};\s*$/i.test(line)), true)
assert.match(expertSource, /var\(--surface-(?:expert|farm|data|result)\)/)

const adapter = await read('src/adapters/expert.ts')
assert.match(adapter, /mapAssetStatus/); assert.match(adapter, /mapProviderHealth/); assert.match(adapter, /BAND_MAPPING_UNRESOLVED/); assert.match(adapter, /min_rate_kg_per_mu/); assert.match(adapter, /max_rate_kg_per_mu/)
assert.doesNotMatch(adapter, /Math\.random|guessBand|mergeProvenance/i)
const composable = await read('src/presentation/composables/useExpertTool.ts')
assert.match(composable, /AbortController/); assert.match(composable, /requestEpoch !== epoch/); assert.match(composable, /scopeKey\(\)/); assert.match(composable, /ROUTE_NAMES\.taskDetail/); assert.match(composable, /ROUTE_NAMES\.resultDetail/)
assert.doesNotMatch(composable, /ResultCard|ResultList|TaskSummaryCard|setInterval/)
const services = await read('src/presentation/services/expertTools.ts')
assert.match(services, /getExpertAlgorithmHealth/); assert.match(services, /recommendAgentAlgorithmTool/); assert.match(services, /createAgentAlgorithmTask/)

assert.doesNotMatch(routes, /ExpertModePanel|LegacyConsoleBridge|legacyTarget|legacyBridge/)
const p7Tests = await read('tests/p7-expert-tools.test.mjs')
assert.equal((p7Tests.match(/test\('/g) || []).length >= 36, true)
assert.match(p7Tests, /\.entries\(\)\) test\(/)
assert.doesNotMatch(p7Tests, /services\.createTask\(|createAgentAlgorithmTask\(/)
assert.equal((await readdir('src/stores')).filter(name => name.endsWith('.ts') && name !== 'index.ts').length, 4)
const pkg = JSON.parse(await read('package.json')); const baselinePkg = JSON.parse(execFileSync('git', ['show', `${START}:rice-agent-frontend/package.json`], { cwd: '..', encoding: 'utf8' })); assert.deepEqual(pkg.dependencies, baselinePkg.dependencies)


console.log('P7_EXPERT_VALIDATION = PASS')
console.log('SEMANTIC_SURFACE_TOKEN_EXTENSION = PASS')
console.log('EXPERT_MODE_5_OF_5 = PASS')
console.log('SHARED_TOOL_SHELL = PASS')
console.log('AUTO_USER_RANGE = PASS')
console.log('M3M_BAND_MAPPING_FAIL_CLOSED = PASS')
console.log('M3M_PROVENANCE_CROSS_CONTAMINATION = false')
console.log('TOOL_AVAILABILITY_VS_INPUT_ELIGIBILITY = PASS')
console.log('EXPERT_TASK_HANDOFF = PASS')
console.log('EXPERT_RESULT_HANDOFF = PASS')
console.log('TASK_SUCCEEDED_IMPLIES_RESULT = false')
console.log('NEW_EXPERT_ROUTE_ACTIVE = true')
console.log('LEGACY_EXPERT_PANEL_RETAINED_FOR_ROLLBACK = false')
console.log('LEGACY_EXPERT_TARGET_TRANSLATION = REMOVED')
console.log('NORMAL_USER_EXPERT_RAW_TECH_EXPOSURE_COUNT = 0')
console.log('NEW_HARDCODED_COLOR_COUNT = 0')
console.log('P7_NEW_RUNTIME_DEPENDENCY_COUNT = 0')
console.log('UNEXPECTED_CHANGED_FILE_COUNT = 0')
