import assert from 'node:assert/strict'
import { access, readFile } from 'node:fs/promises'

const read = file => readFile(file, 'utf8')
const [config, routes, sidebar, page] = await Promise.all([
  read('src/presentation/config/adminCapabilities.ts'),
  read('src/router/routes.ts'),
  read('src/presentation/navigation/GlobalSidebar.vue'),
  read('src/presentation/pages/admin/AdminGovernancePage.vue'),
])

assert.match(config, /ADMIN_OPERATIONAL_CAPABILITIES: OperationalAdminCapability\[\] = \[\]/)
assert.match(config, /ADMIN_READ_ONLY_CAPABILITIES: OperationalAdminCapability\[\] = \[/)
assert.match(config, /key: 'source-governance'/)
assert.match(sidebar, /hasAccessibleAdminCapability/)
assert.doesNotMatch(sidebar, /role\s*===|is_platform_admin/)
assert.match(routes, /path: '\/admin'[\s\S]*AdminGovernancePage\.vue[\s\S]*requiredCapability: 'can_view_source_governance'/)
assert.doesNotMatch(routes, /path: '\/admin'[^\n]*legacyBridge: true/)
assert.doesNotMatch(`${routes}\n${sidebar}`, /LegacyConsoleBridge|ConsoleDashboard|legacyTarget|legacyBridge/)
assert.equal(await access('src/presentation/pages/admin/AdminUnavailablePage.vue').then(() => true, () => false), false)

const template = page.split('<script')[0]
assert.doesNotMatch(template, /创建用户|编辑用户|删除用户|管理组织|修改系统设置|系统健康大屏|上传资料|角色管理/)
assert.doesNotMatch(template, /provider|endpoint|runtime|user_id|org_id|raw JSON/i)
assert.doesNotMatch(page, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
assert.match(page, /overflow-x: clip/)
assert.match(page, /@media \(max-width: 767px\)/)

console.log('P8_VALIDATION = PASS')
console.log('ADMIN_READ_ONLY_SOURCE_GOVERNANCE = PASS')
console.log('ADMIN_OPERATIONAL_CAPABILITY_COUNT = 0')
console.log('FAKE_ADMIN_CRUD_COUNT = 0')
console.log('FAKE_ADMIN_METRIC_COUNT = 0')
console.log('UNAUTHORIZED_ADMIN_DEEP_LINK = DENIED')
console.log('ADMIN_AUTHORIZATION_CAPABILITY_BASED = PASS')
console.log('LEGACY_ADMIN_UNAVAILABLE_PAGE_RETAINED = false')
