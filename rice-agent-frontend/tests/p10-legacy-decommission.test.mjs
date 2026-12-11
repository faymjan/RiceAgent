import assert from 'node:assert/strict'
import { access, readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(path, 'utf8')
const exists = async path => access(path).then(() => true, () => false)

test('1 imagery upload is owned by authorized Field and Data product surfaces', async () => {
  const [page, fieldData, assetsPage, upload] = await Promise.all([
    read('src/presentation/pages/fields/FieldDetailPage.vue'),
    read('src/presentation/components/fields/FieldData.vue'),
    read('src/presentation/pages/assets/AssetsPage.vue'),
    read('src/components/rice-agent/ImageryUploadCenter.vue'),
  ])
  assert.match(page, /:farm-id="state\.field\.value\.farmId"/)
  assert.match(page, /:field-id="state\.field\.value\.fieldId"/)
  assert.match(page, /@uploaded="state\.load"/)
  assert.match(fieldData, /context-locked/)
  assert.match(assetsPage, /uploadScopeComplete/)
  assert.match(assetsPage, /context-locked/)
  assert.match(upload, /farms\.value\.find[\s\S]*props\.farmId/)
  assert.match(upload, /fields\.value\.find[\s\S]*props\.fieldId/)
  assert.match(upload, /seasons\.value\.some[\s\S]*props\.seasonId/)
  assert.doesNotMatch(fieldData, /Legacy|兼容/)
})

test('2 record write capabilities stay backend-gated and field-scoped', async () => {
  const [page, records] = await Promise.all([
    read('src/presentation/pages/fields/FieldDetailPage.vue'),
    read('src/presentation/components/fields/FieldRecords.vue'),
  ])
  assert.match(page, /can_manage_cultivation_records/)
  assert.match(page, /can_manage_fertilizer_records/)
  assert.match(records, /farm_id: props\.farmId/)
  assert.match(records, /field_id: props\.fieldId/)
  assert.doesNotMatch(records, /Legacy|legacy|兼容/)
})

test('3 logout remains an explicit global capability', async () => {
  const sidebar = await read('src/presentation/navigation/GlobalSidebar.vue')
  assert.match(sidebar, /authStore\.logoutCurrentSession\(\)/)
  assert.match(sidebar, /ROUTE_NAMES\.login/)
  assert.match(sidebar, /aria-label="退出登录"/)
})

test('4 decommissioned frontend sources are absent', async () => {
  for (const path of [
    'src/router/legacyTargets.ts',
    'src/presentation/bridges/LegacyAssistantBridge.vue',
    'src/presentation/bridges/LegacyTaskResultBridge.vue',
    'src/presentation/bridges/LegacyConsoleBridge.vue',
    'src/views/rice-agent/RiceAgentDashboard.vue',
    'src/views/rice-agent/ConsoleDashboard.vue',
  ]) assert.equal(await exists(path), false, path)
})
