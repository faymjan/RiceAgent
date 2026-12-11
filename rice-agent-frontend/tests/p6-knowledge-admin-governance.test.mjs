import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(path, 'utf8')
const [routes, knowledge, workspace, admin, sidebar, capabilities, evidence, handoff] = await Promise.all([
  read('src/router/routes.ts'), read('src/presentation/pages/knowledge/KnowledgePage.vue'), read('src/presentation/composables/useKnowledgeWorkspace.ts'), read('src/presentation/pages/admin/AdminGovernancePage.vue'), read('src/presentation/navigation/GlobalSidebar.vue'), read('src/presentation/config/adminCapabilities.ts'), read('src/presentation/components/evidence/EvidenceList.vue'),
  // Superseded by the P7 canonical cross-module handoff contract: Knowledge
  // consumes the shared safe origin resolver instead of a narrower local union.
  read('src/presentation/composables/useCrossModuleHandoff.ts'),
])

test('P6 knowledge is secondary and retains the canonical origin-aware returns', () => {
  assert.match(knowledge, /handoffOrigin, handoffReturnLabel, handoffReturnTarget/)
  assert.match(handoff, /export type HandoffOrigin = 'assistant' \| 'field' \| 'tool' \| 'result' \| 'evidence' \| 'direct'/)
  assert.match(handoff, /返回智能助手/)
  assert.match(handoff, /返回成果/)
  assert.match(handoff, /返回上一层/)
  assert.match(handoff, /ROUTE_NAMES\.assistantConversation/)
  assert.match(handoff, /ROUTE_NAMES\.resultDetail/)
})

test('P6 preserves PAGE_LEVEL and SOURCE_LEVEL_ONLY as visibly separate evidence states', () => {
  assert.match(knowledge, /页级依据可用/)
  assert.match(knowledge, /来源级资料/)
  assert.match(knowledge, /暂无可信页码/)
  assert.match(knowledge, /当前资料只能确认来源，不提供可信页码或页面定位/)
  assert.match(knowledge, /<EvidenceList :evidence="workspace\.evidence\.value"/)
  assert.match(evidence, /知识依据列表/)
})

test('P6 failure states are truth-safe and do not render transport copy', () => {
  assert.match(workspace, /failureKind/)
  assert.match(workspace, /当前账号暂时无法查看这批资料/)
  assert.doesNotMatch(knowledge.split('<script')[0], /\b403\b|Forbidden|endpoint|permission scope|backend/i)
})

test('P6 admin is a read-only source-governance capability, never a fabricated administration surface', () => {
  assert.match(routes, /path: '\/admin'[\s\S]*AdminGovernancePage\.vue[\s\S]*requiredCapability: 'can_view_source_governance'/)
  assert.match(capabilities, /ADMIN_READ_ONLY_CAPABILITIES[\s\S]*can_view_source_governance/)
  assert.match(admin, /只读/)
  assert.match(admin, /来源详情/)
  assert.doesNotMatch(admin.split('<script')[0], /新增用户|角色管理|审计日志|API Key|系统设置|上传资料|删除资料|保存配置/i)
})

test('P6 does not disclose Admin to an unauthorized user in the secondary entry', () => {
  assert.match(sidebar, /hasAccessibleAdminCapability/)
  assert.match(sidebar, /v-if="canAccessAdmin"/)
  assert.doesNotMatch(sidebar, /can_view_system_settings\)\)/)
})
