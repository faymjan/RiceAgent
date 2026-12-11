import assert from 'node:assert/strict'
import { access as fileAccess, readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())

const access = await vite.ssrLoadModule('/src/router/access.ts')
const navigation = await vite.ssrLoadModule('/src/presentation/navigation/navigationModel.ts')
const routeSource = await readFile('src/router/routes.ts', 'utf8')
const routerSource = await readFile('src/router/index.ts', 'utf8')

const lockedPaths = [
  '/', '/auth/login', '/assistant', '/assistant/c/:conversationId', '/farms', '/fields/:fieldId',
  '/results', '/results/:resultId', '/tasks', '/tasks/:taskId', '/expert', '/expert/cultivation',
  '/expert/phenology', '/expert/rgb', '/expert/multispectral', '/expert/satellite', '/admin',
]

const context = {
  ui_capabilities: { can_view_system_settings: false },
}

test('locked route table and root redirect are declared', () => {
  for (const path of lockedPaths) assert.match(routeSource, new RegExp(`path: ['\"]${path.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}['\"]`))
  assert.match(routeSource, /path: '\/'[\s\S]*redirect: \{ name: ROUTE_NAMES\.assistant \}/)
})

test('login and controlled unknown-route fallback exist', () => {
  assert.match(routeSource, /path: '\/auth\/login'/)
  assert.match(routeSource, /path: '\/:pathMatch\(\.\*\)\*'/)
  assert.match(routeSource, /name: ROUTE_NAMES\.notFound/)
})

test('entity route parameters accept conservative IDs only', () => {
  assert.equal(access.isSafeEntityId('task_2026-A'), true)
  for (const value of ['../secret', 'a/b', 'a b', '<script>', 'https:', '', 'a'.repeat(129)]) {
    assert.equal(access.isSafeEntityId(value), false)
  }
  assert.match(routerSource, /conversationId.*fieldId.*resultId.*taskId/)
})

test('internal redirects reject external, protocol-relative and encoded backslash targets', () => {
  assert.equal(access.sanitizeInternalRedirect('/results/result_1?tab=summary'), '/results/result_1?tab=summary')
  for (const value of ['https://evil.example', '//evil.example', '/%5Cevil.example', '/%2F%2Fevil.example', '/auth/login']) {
    assert.equal(access.sanitizeInternalRedirect(value), null)
  }
})

test('authenticated route access uses the supplied App auth context', () => {
  assert.deepEqual(access.evaluateRouteAccess({ requiresAuth: true }, null), { allowed: false, reason: 'authentication-required' })
  assert.equal(access.evaluateRouteAccess({ requiresAuth: true }, context).allowed, true)
})

test('admin direct route is denied without the existing capability', () => {
  assert.deepEqual(
    access.evaluateRouteAccess({ requiresAuth: true, requiredCapability: 'can_view_system_settings' }, context),
    { allowed: false, reason: 'capability-required' },
  )
})

test('opaque legacy target authority is absent', async () => {
  assert.equal(await fileAccess('src/router/legacyTargets.ts').then(() => true, () => false), false)
  assert.doesNotMatch(routeSource, /legacyTarget|legacyBridge/)
})

test('named routes replace opaque compatibility navigation', () => {
  for (const name of ['assistant', 'farms', 'results', 'tasks', 'expert']) {
    assert.match(routeSource, new RegExp(`name: ROUTE_NAMES\\.${name}`))
  }
})

test('active navigation is derived only from route product area', () => {
  assert.equal(navigation.activeNavigationForProductArea('workbench'), 'assistant')
  assert.equal(navigation.activeNavigationForProductArea('production'), 'farms')
  assert.equal(navigation.activeNavigationForProductArea('analysis'), 'outcomes')
  assert.equal(navigation.activeNavigationForProductArea('professional'), 'tools')
  assert.equal(navigation.activeNavigationForProductArea('system'), null)
  assert.equal(navigation.activeNavigationForProductArea(undefined), null)
})

test('new product routes are active while Admin uses the controlled P6 read-only governance boundary', () => {
  assert.match(routeSource, /default: \(\) => import\('@\/presentation\/pages\/assistant\/AssistantPage\.vue'\)/)
  assert.match(routeSource, /path: '\/assistant'[\s\S]*components: assistantComponents/)
  assert.match(routeSource, /path: '\/assistant\/c\/:conversationId'[\s\S]*components: assistantComponents/)
  assert.doesNotMatch(routeSource, /const assistantMeta = \{[^\n]*legacyBridge: true/)
  assert.match(routeSource, /path: '\/results'[\s\S]*ResultsPage\.vue/)
  assert.match(routeSource, /path: '\/results\/:resultId'[\s\S]*ResultDetailPage\.vue/)
  assert.match(routeSource, /path: '\/tasks'[\s\S]*TasksPage\.vue/)
  assert.match(routeSource, /path: '\/tasks\/:taskId'[\s\S]*TaskDetailPage\.vue/)
  assert.doesNotMatch(routeSource, /const (?:resultsMeta|tasksMeta) = \{[^\n]*legacyBridge: true/)
  assert.match(routeSource, /path: '\/farms'[\s\S]*FarmsPage\.vue/)
  assert.match(routeSource, /path: '\/fields\/:fieldId'[\s\S]*FieldDetailPage\.vue/)
  assert.doesNotMatch(routeSource, /const farmsMeta = \{[^\n]*legacyBridge: true/)
  assert.match(routeSource, /path: '\/expert'[\s\S]*ExpertIndexPage\.vue/)
  assert.equal((routeSource.match(/ProfessionalToolPage\.vue/g) || []).length, 5)
  assert.doesNotMatch(routeSource, /const expertMeta = \{[^\n]*legacyBridge: true/)
  // superseded-by-P6: `/admin` is the real, capability-gated source
  // governance workspace, not the retired unavailable-console page.
  assert.match(routeSource, /path: '\/admin'[\s\S]*AdminGovernancePage\.vue[\s\S]*requiredCapability: 'can_view_source_governance'/)
  assert.doesNotMatch(routeSource, /path: '\/admin'[^\n]*legacyBridge: true/)
})
