import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const read = file => readFile(file, 'utf8')
const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())

const navigation = await vite.ssrLoadModule('/src/presentation/navigation/navigationModel.ts')
const [tokens, globalCss, shell, sidebar, pageLayout, routes] = await Promise.all([
  read('src/design/tokens.css'),
  read('src/styles/global.css'),
  read('src/presentation/layouts/AppShell.vue'),
  read('src/presentation/navigation/GlobalSidebar.vue'),
  read('src/presentation/layouts/AppPageLayout.vue'),
  read('src/router/routes.ts'),
])

test('1 final freeze semantic token roles own the two workspace bases and accents', () => {
  for (const [name, value] of Object.entries({
    'workspace-business': '#FAFBFB',
    'workspace-assistant': '#EEF2F3',
    'sidebar-surface': '#EDF3F3',
    'section-surface': '#FFFFFF',
    'selected-surface': '#D8F2F1',
    'data-primary': '#4B83DA',
    'data-strong': '#1C527C',
    'field-primary': '#2A9A73',
    'evidence-paper': '#FFF9ED',
    'text-primary': '#17242D',
    'text-secondary': '#405055',
    'text-tertiary': '#68777C',
    'brand-primary': '#00BEBD',
    'brand-hover': '#00AAA9',
    'brand-active': '#086F6E',
    'ai-accent': '#756DE8',
  })) assert.match(tokens, new RegExp(`--v2-color-${name}: ${value};`))
  assert.match(tokens, /--v2-color-bg-canvas: var\(--v2-color-workspace-business\);/)
  assert.match(tokens, /--v2-font-family-sans: 'Microsoft YaHei', 'Noto Sans CJK SC', 'PingFang SC'/)
})

test('1a dark mode keeps semantic counterparts without changing light authority', () => {
  assert.match(tokens, /:root\[data-theme='dark'\] \{[\s\S]*color-scheme: dark;/)
  for (const name of ['bg-canvas', 'bg-surface', 'text-primary', 'text-secondary', 'brand-primary', 'ai-accent']) {
    assert.match(tokens, new RegExp(`:root\\[data-theme='dark'\\][\\s\\S]*--v2-color-${name}:`))
  }
  assert.match(tokens, /:root\[data-theme='dark'\][\s\S]*--v2-focus-ring: 0 0 0 3px/)
})

test('2 old production aliases resolve through V2 semantic tokens', () => {
  assert.match(tokens, /--app-color-page-bg: var\(--v2-color-bg-canvas\);/)
  assert.match(tokens, /--app-color-primary: var\(--v2-color-brand-primary\);/)
  assert.match(tokens, /--app-color-success: var\(--v2-color-state-success\);/)
  assert.match(globalCss, /--rice-bg: var\(--app-color-page-bg\);/)
  assert.doesNotMatch(globalCss, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
})

test('3 R0 navigation exposes exactly four ordinary-user destinations', () => {
  assert.equal(navigation.PRIMARY_NAVIGATION.length, 4)
  assert.deepEqual(navigation.PRIMARY_NAVIGATION.map(item => item.label), ['智能助手', '我的农田', '任务与成果', '专业工具'])
  assert.deepEqual(navigation.VISIBLE_PRIMARY_NAVIGATION.map(item => item.label), ['智能助手', '我的农田', '任务与成果', '专业工具'])
  assert.equal(navigation.VISIBLE_PRIMARY_NAVIGATION.length, 4)
})

test('4 Data and Knowledge routes remain implemented without primary-nav duplication', () => {
  assert.equal(navigation.PRIMARY_NAVIGATION.some(candidate => candidate.key === 'data' || candidate.key === 'knowledge'), false)
  assert.match(routes, /path: ['"]\/assets['"]/)
  assert.match(routes, /path: ['"]\/knowledge['"]/)
})

test('5 Professional tools is primary while Admin stays capability-gated by the P6 read-only governance contract', () => {
  assert.deepEqual(navigation.PRIMARY_NAVIGATION.find(item => item.key === 'tools')?.routeName, 'expert')
  assert.equal(navigation.PRIMARY_NAVIGATION.some(item => item.key === 'admin'), false)
  // superseded-by-P6: Admin no longer promises operational system settings;
  // it exposes only the real, read-only source-governance capability.
  assert.match(sidebar, /hasAccessibleAdminCapability/)
  assert.match(sidebar, /知识与来源/)
})

test('6 route meta is the only product-area authority', () => {
  assert.equal(navigation.activeNavigationForProductArea('workbench'), 'assistant')
  assert.equal(navigation.activeNavigationForProductArea('production'), 'farms')
  assert.equal(navigation.activeNavigationForProductArea('analysis'), 'outcomes')
  assert.equal(navigation.activeNavigationForProductArea('data'), 'farms')
  assert.equal(navigation.activeNavigationForProductArea('professional'), 'tools')
  assert.equal(navigation.activeNavigationForProductArea('system'), null)
  assert.match(routes, /const assistantMeta = \{[^\n]*productArea: 'workbench'/)
  assert.match(routes, /const farmsMeta = \{[^\n]*productArea: 'production'/)
  assert.match(routes, /const expertMeta = \{[^\n]*productArea: 'professional'/)
})

test('7 AppShell owns navigation, top context, workspace bases, and gated context boundaries', () => {
  assert.match(shell, /<GlobalSidebar[\s\S]*app-shell__workspace[\s\S]*<main id="primary-workspace"[\s\S]*app-shell__top-context[\s\S]*<AppSidecarShell v-if="contextSlotEnabled"/)
  assert.match(shell, /route\.meta\.contextPanel === 'persistent'/)
  assert.match(shell, /<RouterView name="context"/)
  assert.match(shell, /data-product-area='workbench'[\s\S]*workspace-assistant/)
  assert.match(shell, /closeNavigationOnEscape/)
})

test('8 navigation uses the R0 272 and compact clamp width authority', () => {
  assert.match(tokens, /--v2-navigation-expanded: 272px;/)
  assert.match(tokens, /--v2-navigation-compact: clamp\(236px, 18\.9vw, 272px\);/)
  assert.match(sidebar, /flex: 0 0 var\(--v2-navigation-expanded\)/)
  assert.match(sidebar, /v2-navigation-compact/)
})

test('9 responsive shell keeps a persistent compact sidebar at 1024 and uses four-item mobile bottom navigation below 768', () => {
  assert.match(sidebar, /@media \(min-width: 769px\) and \(max-width: 1439px\)/)
  assert.doesNotMatch(sidebar, /@media \(min-width: 768px\) and \(max-width: 1024px\)/)
  assert.match(sidebar, /@media \(max-width: 768px\)[\s\S]*bottom: 0[\s\S]*position: fixed[\s\S]*grid-template-columns: repeat\(4/)
  assert.match(shell, /tabletNavigationOpen/)
  assert.match(shell, /@media \(max-width: 768px\)[\s\S]*padding-bottom: var\(--v2-content-safe-bottom\)/)
  assert.match(tokens, /--v2-mobile-bottom-nav-height: 66px;/)
  assert.match(tokens, /--v2-content-safe-bottom: calc\(var\(--v2-mobile-bottom-nav-height\) \+ var\(--v2-mobile-safe-bottom\)\);/)
})

test('10 page width primitive exposes only reading, standard, wide, and fluid modes', () => {
  for (const width of ['reading', 'standard', 'wide']) assert.match(pageLayout, new RegExp(`app-page-layout--${width}[^}]+var\\(--v2-content-${width}\\)`))
  assert.match(pageLayout, /app-page-layout--fluid \{ max-width: none; \}/)
  const declarations = [...pageLayout.matchAll(/(?:^|[;{])\s*max-width:\s*([^;)]+);/gm)].map(match => match[1].trim())
  assert.equal(declarations.some(value => /^\d+px$/.test(value)), false)
})

test('11 shared interaction primitives consume the unified focus contract', async () => {
  for (const file of ['AppButton.vue', 'AppInput.vue', 'AppSelect.vue', 'AppIconButton.vue', 'AppDrawer.vue', 'AppModal.vue', 'AppTabs.vue']) {
    const source = await read(`src/design/components/${file}`)
    assert.match(source, /--app-focus-ring/)
    assert.match(source, /--app-focus-outline/)
    assert.match(source, /--app-focus-offset/)
  }
  assert.match(sidebar, /:focus-visible/)
})

test('12 default Card no longer combines surface, border, and raised shadow', async () => {
  const card = await read('src/design/components/AppCard.vue')
  assert.match(card, /\.app-card \{[\s\S]*box-shadow: var\(--app-shadow-0\)/)
  assert.match(card, /app-card--interactive:hover[^}]+box-shadow: var\(--app-shadow-2\)/)
})

test('13 authenticated routes preserve canonical authorization capabilities as later product routes are added', () => {
  assert.equal((routes.match(/\{ path:/g) || []).length, 21)
  // superseded-by-P6: the former settings assertion is replaced by the
  // canonical, real read-only source-governance capability.
  for (const capability of ['can_use_general_chat', 'can_view_user_console', 'can_view_imagery', 'can_view_algorithm_results', 'can_view_algorithm_tasks', 'can_create_algorithm_tasks', 'can_view_source_governance']) {
    assert.match(routes, new RegExp(capability))
  }
})

test('14 P1 shared visual primitives distinguish structure, selected objects and global states', async () => {
  const index = await read('src/design/index.ts')
  for (const component of ['AppWorkspace', 'AppSection', 'AppBusinessObject', 'AppSelectedObject', 'AppStateObject', 'AppLoadingState', 'AppErrorState', 'AppUnauthorizedState', 'AppDegradedState', 'AppDivider', 'AppInlineAction', 'AppDrawerShell', 'AppSidecarShell', 'AppResponsiveContainer']) {
    assert.match(index, new RegExp(`export \\{ default as ${component} \\}`))
  }
  const [stateObject, unauthorizedState] = await Promise.all([
    read('src/design/components/AppStateObject.vue'),
    read('src/design/components/AppUnauthorizedState.vue'),
  ])
  assert.match(stateObject, /loading' \| 'empty' \| 'error' \| 'unauthorized' \| 'degraded'/)
  assert.match(unauthorizedState, /受限对象不会显示/)
})
