import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

// Superseded-by-P6 contract: the former unavailable-console boundary is now a
// real, read-only source-governance workspace backed by an existing capability.
const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const admin = await vite.ssrLoadModule('/src/presentation/config/adminCapabilities.ts')
const routeSource = await readFile('src/router/routes.ts', 'utf8')
const sidebarSource = await readFile('src/presentation/navigation/GlobalSidebar.vue', 'utf8')
const pageSource = await readFile('src/presentation/pages/admin/AdminGovernancePage.vue', 'utf8')
const pageTemplate = pageSource.split('<script')[0]

test('1 legacy Console modules retain a complete classification ledger', () => {
  assert.equal(admin.CONSOLE_MODULE_FINAL_CLASSIFICATIONS.length, 31)
  assert.equal(new Set(admin.CONSOLE_MODULE_FINAL_CLASSIFICATIONS.map(item => item.key)).size, 31)
})
test('2 P6 adds exactly the real read-only source-governance capability', () => {
  assert.equal(admin.ADMIN_OPERATIONAL_CAPABILITY_COUNT, 0)
  assert.equal(admin.ADMIN_READ_ONLY_CAPABILITY_COUNT, 1)
  assert.deepEqual(admin.ADMIN_READ_ONLY_CAPABILITIES.map(item => item.key), ['source-governance'])
  assert.equal(admin.hasAccessibleAdminCapability({ can_view_source_governance: true }), true)
  assert.equal(admin.hasAccessibleAdminCapability({ can_view_system_settings: true }), false)
})
test('3 Admin remains secondary and capability-projected', () => {
  assert.match(sidebarSource, /hasAccessibleAdminCapability/)
  assert.doesNotMatch(sidebarSource, /role\s*===|is_platform_admin|platform_admin/)
  assert.match(sidebarSource, /route\.name === ROUTE_NAMES\.admin/)
})
test('4 Admin route uses the P6 real capability and implementation', () => {
  assert.match(routeSource, /path: '\/admin'[\s\S]*AdminGovernancePage\.vue[\s\S]*requiredCapability: 'can_view_source_governance'/)
  assert.doesNotMatch(routeSource, /path: '\/admin'[\s\S]*AdminUnavailablePage\.vue/)
  assert.doesNotMatch(routeSource, /path: '\/admin'[^\n]*LegacyConsoleBridge/)
})
test('5 governance detail is source-led and has only a real view action', () => {
  assert.match(pageTemplate, /知识与来源/)
  assert.match(pageTemplate, /查看来源/)
  assert.match(pageTemplate, /sourceEvidence/)
  assert.doesNotMatch(pageTemplate, /创建用户|编辑用户|删除用户|管理组织|审核来源|修改系统设置|上传资料|批准来源/)
  assert.doesNotMatch(pageTemplate, /<textarea|<select/)
})
test('6 Admin renders no fake management metric or dashboard state', () => {
  assert.doesNotMatch(pageTemplate, /服务正常|高风险异常|待处理|metric|统计待接入|KPI/)
  assert.doesNotMatch(pageTemplate, /AppCard|建设中|即将上线/)
})
test('7 governed user products are not duplicated as Admin modules', () => {
  assert.doesNotMatch(pageTemplate, /土壤数据|影像资产|算法任务|农事记录|施肥记录|专业工具/)
})
test('8 Admin copy keeps technical identifiers out of the user surface', () => {
  assert.doesNotMatch(pageTemplate, /provider|endpoint|runtime|raw JSON|service key|user_id|org_id/i)
})
test('9 Admin uses semantic token styling and bounded mobile layout', () => {
  assert.doesNotMatch(pageSource, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
  assert.match(pageSource, /overflow-x: clip/)
  assert.match(pageSource, /@media \(max-width: 767px\)/)
  assert.doesNotMatch(pageSource, /min-width:\s*(?:[4-9]\d{2}|\d{4,})px/)
})
test('10 legacy Console rollback bridge remains decommissioned', async () => {
  const { access } = await import('node:fs/promises')
  assert.equal(await access('src/presentation/bridges/LegacyConsoleBridge.vue').then(() => true, () => false), false)
})
