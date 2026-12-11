import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import { join, relative } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const read = path => readFile(join(root, path), 'utf8')
const [sidebar, shell, navigation, routes, fixture] = await Promise.all([
  read('src/presentation/navigation/GlobalSidebar.vue'),
  read('src/presentation/layouts/AppShell.vue'),
  read('src/presentation/navigation/navigationModel.ts'),
  read('src/router/routes.ts'),
  read('tests/fixtures/final-ui-visual-fixture-backend.mjs'),
])

async function sourceFiles(directory) {
  const result = []
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name)
    if (entry.isDirectory()) result.push(...await sourceFiles(path))
    else if (/\.(?:ts|vue|css)$/.test(entry.name)) result.push(path)
  }
  return result
}

test('P1.1 primary navigation remains the four frozen destinations', () => {
  const block = navigation.match(/PRIMARY_NAVIGATION:[\s\S]*?= \[([\s\S]*?)\n\]/)?.[1] || ''
  const items = [...block.matchAll(/\{ key: '([^']+)', label: '([^']+)'/g)].map(match => ({ key: match[1], label: match[2] }))
  assert.equal(items.length, 4)
  assert.deepEqual(items.map(item => item.label), ['智能助手', '我的农田', '任务与成果', '专业工具'])
  assert.equal(items.some(item => /knowledge|admin/i.test(item.key)), false)
})

test('P1.1 sidebar brand and user area expose product copy, not implementation identity', () => {
  assert.match(sidebar, /水稻智慧生产智能体/)
  assert.doesNotMatch(sidebar, /稷元·知稻|scope_summary\.org_scope|visual_fixture_org|visual_fixture_user/)
  assert.match(sidebar, /currentFarm\?\.farm_name \|\| '当前组织'/)
})

test('P1.1 assistant secondary content is route-scoped', () => {
  assert.match(sidebar, /v-if="activeKey === 'assistant'"[\s\S]*新建对话[\s\S]*搜索对话[\s\S]*最近对话/)
  assert.match(sidebar, /v-else-if="activeKey === 'farms'"/)
  assert.match(sidebar, /v-else-if="activeKey === 'outcomes'"/)
  assert.match(sidebar, /v-else-if="activeKey === 'tools'"/)
})

test('P1.1 Farms secondary grammar is real-data backed', () => {
  for (const label of ['农田导航', '最近访问', '农场分组', '当前生产季']) assert.match(sidebar, new RegExp(label))
  for (const source of ['authorizedFields', 'authorizedFarms', 'authorizedSeasons', 'currentSeason']) assert.match(sidebar, new RegExp(source))
  assert.doesNotMatch(sidebar, /farm_visual_|field_visual_|season_visual_/)
})

test('P1.1 Results and Tools secondary grammars do not reuse conversations', () => {
  assert.match(sidebar, /id="outcome-navigation-title">任务与成果[\s\S]*>成果<[\s\S]*>任务记录</)
  assert.match(sidebar, /id="tool-navigation-title">专业工具[\s\S]*栽培规划[\s\S]*生育预测[\s\S]*空间追肥/)
  assert.match(sidebar, /isResultRoute[\s\S]*isTaskRoute/)
})

test('P1.1 mobile and tablet topbar is one clean left-center-right composition', () => {
  assert.match(shell, /app-shell__navigation-trigger[\s\S]*app-shell__top-context-copy[\s\S]*app-shell__context-action/)
  assert.match(shell, /@media \(max-width: 768px\)[\s\S]*grid-template-columns: var\(--v2-control-md\) minmax\(0, 1fr\) var\(--v2-control-md\)/)
  assert.match(shell, /data-product-area='workbench'[\s\S]*:deep\(\.context-bar\) \{ display: none; \}/)
  assert.doesNotMatch(shell, /workspaceHint|当前工作区|业务工作区/)
})

test('P1.1 topbar titles and contextual actions use frozen labels', () => {
  for (const label of ['智能助手', '我的农田', '任务与成果', '专业工具']) assert.match(shell, new RegExp(label))
  assert.match(shell, /productArea\.value === 'workbench' \? '上下文' : '问智能助手'/)
  assert.match(shell, /label="打开全局导航"/)
})

test('P1.1 mobile bottom navigation has four items, aria-current, and no active pill', () => {
  assert.match(sidebar, /:aria-current="activeKey === item\.key \? 'page' : undefined"/)
  assert.match(sidebar, /@media \(max-width: 768px\)[\s\S]*grid-template-columns: repeat\(4/)
  assert.match(sidebar, /global-sidebar__link--active \{ background: transparent; box-shadow: none;/)
  assert.match(sidebar, /global-sidebar__link--active::before \{ background: var\(--v2-color-data-strong\); bottom: auto; height: 2px;[\s\S]*top: calc/)
})

test('P1.1 mobile drawer restores the full unified sidebar from the left action', () => {
  assert.match(sidebar, /global-sidebar\.global-sidebar--drawer-open[\s\S]*height: 100dvh[\s\S]*width: min\(330px, 88vw\)/)
  assert.match(sidebar, /global-sidebar--drawer-open \.global-sidebar__secondary \{ display: block; \}/)
  assert.match(shell, /tabletNavigationOpen[\s\S]*关闭全局导航/)
})

test('P1.1 visual fixture uses productized display fields while identifiers stay test-only', () => {
  assert.match(fixture, /display_name: '李宁'/)
  assert.match(fixture, /org_scope: '盐城智慧稻作农场'/)
  assert.match(fixture, /user_id: 'visual_fixture_user'/)
  assert.match(fixture, /TEST ONLY deterministic HTTP fixture/)
})

test('P1.1 production source has no visual fixture or auth-bypass reference', async () => {
  const files = await sourceFiles(join(root, 'src'))
  const findings = []
  for (const file of files) {
    const source = await readFile(file, 'utf8')
    if (/visual_fixture|P6_5_TEST_ONLY|auth[_-]?bypass/i.test(source)) findings.push(relative(root, file))
  }
  assert.deepEqual(findings, [])
  assert.match(routes, /requiresAuth: true/)
})
