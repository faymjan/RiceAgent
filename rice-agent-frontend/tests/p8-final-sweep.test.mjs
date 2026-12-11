import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(path, 'utf8')
const template = source => source.split('<script')[0]

async function allPresentationSource() {
  const files = []
  async function walk(dir) {
    for (const entry of await readdir(dir, { withFileTypes: true })) {
      const path = `${dir}/${entry.name}`
      if (entry.isDirectory()) await walk(path)
      else if (/\.(?:vue|ts|css)$/.test(entry.name)) files.push(await read(path))
    }
  }
  await walk('src/presentation')
  return files.join('\n')
}

const [shell, sidebar, tool, standardParameters, knowledge, admin, result, task, conversationMessage, assetRow, presentation] = await Promise.all([
  read('src/presentation/layouts/AppShell.vue'),
  read('src/presentation/navigation/GlobalSidebar.vue'),
  read('src/presentation/pages/expert/ProfessionalToolPage.vue'),
  read('src/presentation/components/expert/StandardParameters.vue'),
  read('src/presentation/pages/knowledge/KnowledgePage.vue'),
  read('src/presentation/pages/admin/AdminGovernancePage.vue'),
  read('src/presentation/pages/results/ResultDetailPage.vue'),
  read('src/presentation/pages/tasks/TaskDetailPage.vue'),
  read('src/presentation/components/assistant/ConversationMessage.vue'),
  read('src/presentation/components/assets/AssetRow.vue'),
  allPresentationSource(),
])

test('P8 responsive grammar preserves desktop sidebar, compact topbar, and mobile bottom navigation', () => {
  assert.match(sidebar, /@media \(min-width: 769px\) and \(max-width: 1439px\)/)
  assert.match(sidebar, /@media \(max-width: 768px\)/)
  assert.match(sidebar, /global-sidebar--drawer-open/)
  assert.match(shell, /padding-bottom: var\(--v2-content-safe-bottom\)/)
  assert.match(sidebar, /position: fixed; right: 0; top: auto/)
})

test('P8 key responsive surfaces reflow rather than retaining desktop columns on mobile', () => {
  for (const source of [knowledge, admin, result, task]) assert.match(source, /@media \(max-width: 767px\)/)
  assert.match(tool, /@media \(max-width: 768px\)/)
  assert.match(standardParameters, /@media \(max-width: 600px\)/)
  assert.match(standardParameters, /standard-parameters__mode, \.standard-parameters__range \{ grid-template-columns: minmax\(0, 1fr\)/)
  assert.match(knowledge, /knowledge-page__search \{[\s\S]*grid-template-columns: 1fr/)
  assert.match(admin, /admin-governance__ledger button \{[\s\S]*grid-template-columns: minmax\(0, 1fr\) auto/)
})

test('P8 preserves keyboard-visible focus and semantic navigation landmarks on primary page families', () => {
  for (const source of [sidebar, tool, knowledge, admin, result, task]) assert.match(source, /:focus-visible/)
  assert.match(tool, /aria-label="工具导航"/)
  assert.match(result, /aria-label="面包屑"/)
  assert.match(task, /aria-label="面包屑"/)
  assert.match(knowledge, /role="search"/)
  assert.match(knowledge, /knowledge-page__back \{[\s\S]*min-height: var\(--v2-touch-target-min\)/)
  for (const source of [tool, result, task, conversationMessage]) assert.match(source, /min-height: var\(--v2-touch-target-min\)/)
})

test('P8 preserves critical user labels and safe product copy without raw route or backend terms in templates', () => {
  const visible = [tool, knowledge, admin, result, task].map(template).join('\n')
  assert.doesNotMatch(visible, /(?:\b403\b|\b401\b|>\s*(?:Forbidden|Unauthorized|endpoint|permission scope|backend)\s*<)/i)
  assert.doesNotMatch(visible, /\{\{[^}]*?(?:returnTo|fieldId|resultId|taskId|farm_id|field_id|season_id)/i)
  assert.match(standardParameters, /最低 kg\/亩/)
  assert.match(standardParameters, /自定义范围/)
})

test('P8 preserves full long-name readability in compact sidebar and mobile asset rows', () => {
  assert.match(sidebar, /global-sidebar__conversation span \{ overflow-wrap: anywhere; white-space: normal/)
  assert.match(sidebar, /global-sidebar__module-row strong \{ font: var\(--v2-type-label\); overflow-wrap: anywhere; white-space: normal/)
  assert.match(assetRow, /asset-row__identity strong \{ overflow-wrap: anywhere; text-overflow: clip; white-space: normal/)
})

test('P8 safety boundaries remain explicit and do not substitute blocked tool state', () => {
  assert.match(tool, /波段映射尚未确认，因此当前不能执行分析/)
  assert.match(tool, /m3mBlocked/)
  assert.doesNotMatch(`${tool}\n${standardParameters}`, /force.?run|RGB fallback/i)
})
