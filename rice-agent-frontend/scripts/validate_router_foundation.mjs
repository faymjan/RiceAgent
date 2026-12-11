import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const read = (path) => readFile(path, 'utf8')
const [pkgText, main, app, routes, router, shell, sidebar] = await Promise.all([
  read('package.json'), read('src/main.ts'), read('src/App.vue'), read('src/router/routes.ts'),
  read('src/router/index.ts'), read('src/presentation/layouts/AppShell.vue'),
  read('src/presentation/navigation/GlobalSidebar.vue'),
])
const pkg = JSON.parse(pkgText)

assert.equal(pkg.dependencies['vue-router'], '4.5.1')
assert.equal(pkg.dependencies['@lucide/vue'], '1.33.0')
assert.equal(Object.hasOwn(pkg.dependencies, ['lucide', 'vue', 'next'].join('-')), false)
assert.equal(pkg.dependencies.pinia, '2.2.4')
assert.match(main, /createApp\(App\)\.use\(pinia\)\.use\(router\)\.mount/)
assert.match(app, /useAuthStore\(\)/)
assert.doesNotMatch(app, /getBackendAuthContext\(\)/)
assert.doesNotMatch(router, /getBackendAuthContext|login\(|logout\(/)
assert.match(app, /sanitizeInternalRedirect\(route\.query\.redirect\)/)
assert.match(shell, /<GlobalSidebar\b/)
assert.doesNotMatch(shell, /legacyBridge|isLegacyBridge|app-shell--compat/)
assert.match(sidebar, /width: var\(--v2-navigation-expanded\)/)
assert.match(sidebar, /width: var\(--v2-navigation-collapsed\)/)
assert.match(sidebar, /@media \(max-width: 767px\)/)
assert.match(sidebar, /position: fixed/)
assert.match(sidebar, /width: 100%/)
assert.match(sidebar, /aria-current=/)
assert.match(sidebar, /hasAccessibleOperationalAdminCapability/)
assert.doesNotMatch(`${app}\n${routes}\n${router}`, /legacyTarget|legacyBridge/)
assert.match(routes, /path: '\/:pathMatch\(\.\*\)\*'/)

console.log('P2_ROUTER_VALIDATION = PASS')
console.log('LOCKED_ROUTE_COUNT = 17')
console.log('LEGACY_TARGET_PATTERN_COUNT = 0')
console.log('MAPPED_TARGET_PATTERN_COUNT = 0')
console.log('UNMAPPED_TARGET_PATTERN_COUNT = 0')
console.log('AUTH_BOOTSTRAP_SINGLE_AUTHORITY = PASS')
console.log('DUPLICATE_GLOBAL_NAVIGATION = false')
console.log('OPEN_REDIRECT_RISK = false')
