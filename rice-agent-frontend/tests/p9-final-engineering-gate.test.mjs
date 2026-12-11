import { visibleTemplateText } from './helpers/final-product-style.mjs'
import assert from 'node:assert/strict'
import { access, readFile, readdir } from 'node:fs/promises'
import path from 'node:path'
import test from 'node:test'

const read = file => readFile(file, 'utf8')
async function filesUnder(directory, extensions = new Set(['.ts', '.vue', '.css'])) {
  const result = []
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const target = path.join(directory, entry.name)
    if (entry.isDirectory()) result.push(...await filesUnder(target, extensions))
    else if (extensions.has(path.extname(entry.name))) result.push(target)
  }
  return result
}

const sourceFiles = await filesUnder('src')
const source = (await Promise.all(sourceFiles.map(read))).join('\n')
const vueFiles = sourceFiles.filter(file => file.endsWith('.vue'))
const visibleCopy = (await Promise.all(vueFiles.map(async file => visibleTemplateText(await read(file))))).join('\n')
const routes = await read('src/router/routes.ts')
const routeAccess = await read('src/router/access.ts')
const pkg = JSON.parse(await read('package.json'))
const viteConfig = await read('vite.config.ts')

test('1 final route tree contains one canonical route for every product destination', () => {
  const paths = [...routes.matchAll(/\{ path: '([^']+)'/g)].map(match => match[1])
  assert.equal(paths.length, new Set(paths).size)
  for (const expected of ['/assistant', '/assistant/c/:conversationId', '/farms', '/fields/:fieldId', '/results', '/results/:resultId', '/tasks/:taskId', '/expert', '/expert/cultivation', '/expert/phenology', '/expert/rgb', '/expert/multispectral', '/expert/satellite', '/knowledge', '/admin']) {
    assert.equal(paths.filter(item => item === expected).length, 1, expected)
  }
  assert.equal(paths.at(-1), '/:pathMatch(.*)*')
})

test('2 route parameters and redirects fail safe', () => {
  assert.match(routeAccess, /SAFE_ENTITY_ID/)
  assert.match(routeAccess, /sanitizeInternalRedirect/)
  assert.match(routes, /requiredCapability: 'can_view_source_governance'/)
})

test('3 shared deterministic visual fixture has canonical cross-phase naming', async () => {
  for (const file of [
    'tests/fixtures/final-ui-visual-fixture-backend.mjs',
    'tests/fixtures/final-ui-visual-fixture-harness.ts',
    'tests/fixtures/final-ui-visual-fixture-harness.html',
    'tests/fixtures/vite-final-ui-visual.config.mjs',
  ]) assert.equal(await access(file).then(() => true, () => false), true, file)
  for (const file of [
    'tests/fixtures/p6_5-visual-backend.mjs',
    'tests/fixtures/p6_5-visual-harness.ts',
    'tests/fixtures/p6_5-visual-harness.html',
    'tests/fixtures/vite-p6_5-visual-harness.config.mjs',
  ]) assert.equal(await access(file).then(() => true, () => false), false, file)
})

test('4 production source cannot activate or import the test fixture runtime', () => {
  assert.doesNotMatch(source, /TEST_ONLY_VISUAL_FIXTURE|visual_fixture_org|visual_fixture_user|final-ui-visual-fixture|tests\/fixtures/)
  assert.doesNotMatch(viteConfig, /fixture|review|screenshot|test-only/i)
})

test('5 production UI exposes no raw HTTP, enum, fixture, route-state or implementation copy', () => {
  assert.doesNotMatch(visibleCopy, /\b(?:401|403|404|500)\b|Forbidden|Unauthorized/i)
  assert.doesNotMatch(visibleCopy, /\b(?:AUTO|USER_RANGE|PAGE_LEVEL|SOURCE_LEVEL_ONLY|TASK_SUCCEEDED|RESULT_READABLE|BAND_MAPPING_UNRESOLVED)\b/)
  assert.doesNotMatch(visibleCopy, /visual_fixture|test-only|\bQA\b|debug|implementation|DESIGN_REVIEW_REQUIRED/i)
  assert.doesNotMatch(visibleCopy, /\b[a-z]+_[a-z][a-z0-9_]*\b/)
})

test('6 production source contains no debug logging, local path or unresolved final-UI TODO', () => {
  assert.doesNotMatch(source, /console\.(?:log|debug)|\bdebugger\b/)
  assert.doesNotMatch(source, /(?:[A-Z]:\\|\/Users\/|\/home\/)/)
  assert.doesNotMatch(source, /(?:TODO|FIXME)[^\n]*(?:final ui|P[1-9]|assistant|farm|result|tool|knowledge|admin)/i)
})

test('7 superseded unreachable product components are removed', async () => {
  for (const file of [
    'src/presentation/components/expert/AdvancedParameters.vue',
    'src/presentation/pages/admin/AdminUnavailablePage.vue',
  ]) assert.equal(await access(file).then(() => true, () => false), false, file)
  assert.doesNotMatch(routes, /Old[A-Z]|New[A-Z]|Final[A-Z]|V2[A-Z]|AdminUnavailablePage/)
})

test('8 dependency and build configuration remain minimal and reproducible', () => {
  assert.deepEqual(Object.keys(pkg.dependencies).sort(), ['@lucide/vue', 'ol', 'pinia', 'vue', 'vue-router'].sort())
  assert.equal(Object.values({ ...pkg.dependencies, ...pkg.devDependencies }).some(value => /^(?:file:|link:)|[A-Z]:\\/.test(value)), false)
  assert.equal(pkg.scripts.typecheck, 'vue-tsc --noEmit')
  assert.equal(pkg.scripts['test:full'], 'node --test')
})

test('9 final scientific and authorization contracts remain fail closed', async () => {
  const tool = await read('src/presentation/pages/expert/ProfessionalToolPage.vue')
  const adapter = await read('src/adapters/expert.ts')
  const evidence = await read('src/adapters/evidence.ts')
  const task = await read('src/adapters/taskPresentation.ts')
  assert.match(tool, /波段信息尚未得到可信确认，因此当前不能执行/)
  assert.doesNotMatch(tool, /强制继续|强制运行|RGB fallback|自动猜测/i)
  assert.match(adapter, /dose_control_mode/)
  assert.match(adapter, /min_rate_kg_per_mu/)
  assert.match(adapter, /max_rate_kg_per_mu/)
  assert.match(evidence, /PAGE_LEVEL[\s\S]*SOURCE_LEVEL_ONLY/)
  assert.match(task, /result: ResultPresentation \| null/)
  assert.match(task, /是否已有成果仍以真实、匹配且授权的结果为准/)
})

test('10 P9 final test hierarchy has explicit targeted, full and runtime entry points', () => {
  assert.equal(pkg.scripts['test:p9:final'], 'node --test tests/p9-final-engineering-gate.test.mjs')
  assert.equal(pkg.scripts['runtime:p9'], 'node tests/final-ui-runtime-smoke.mjs')
})
