import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const repositoryRoot = resolve(frontendRoot, '..')
const designRoot = join(frontendRoot, 'src', 'design')
const componentRoot = join(designRoot, 'components')
const tokenPath = join(designRoot, 'tokens.css')

const expectedComponents = [
  'AppAlert.vue',
  'AppBadge.vue',
  'AppButton.vue',
  'AppCard.vue',
  'AppDrawer.vue',
  'AppEmptyState.vue',
  'AppIconButton.vue',
  'AppInput.vue',
  'AppModal.vue',
  'AppPageHeader.vue',
  'AppSelect.vue',
  'AppSkeleton.vue',
  'AppStatus.vue',
  'AppTabs.vue',
]

const requiredSemanticTokens = [
  '--app-color-page-bg',
  '--app-color-surface',
  '--app-color-surface-subtle',
  '--app-color-border',
  '--app-color-border-strong',
  '--app-color-text-primary',
  '--app-color-text-secondary',
  '--app-color-text-muted',
  '--app-color-primary',
  '--app-color-primary-hover',
  '--app-color-primary-subtle',
  '--app-color-success',
  '--app-color-success-subtle',
  '--app-color-data',
  '--app-color-evidence',
  '--app-color-warning',
  '--app-color-warning-subtle',
  '--app-color-error',
  '--app-color-error-subtle',
]

const expectedPalette = [
  '#FFFFFF', '#FCFCFD', '#F7F8FA', '#EEF0F3', '#E1E5EA', '#CBD1D9', '#7A8494', '#465163', '#1E2633',
  '#F5F2FF', '#ECE7FF', '#B9ACF7', '#7C6EE6', '#6C5DD3', '#5749B9',
  '#EFFAF6', '#DCF5EC', '#36A780', '#268B6A', '#20735A',
  '#F0F7FF', '#DFEEFF', '#5791E6', '#407BD1',
  '#FFF8EA', '#FCECCB', '#D89A38', '#9D691C',
  '#FFF2F2', '#FDE1E1', '#D96368', '#A93E44',
]

const failures = []
const checks = []

function check(condition, message) {
  checks.push(message)
  if (!condition) failures.push(message)
}

check(existsSync(tokenPath), 'tokens.css exists')
check(existsSync(componentRoot), 'design component directory exists')

const actualComponents = existsSync(componentRoot)
  ? readdirSync(componentRoot).filter(name => name.endsWith('.vue')).sort()
  : []
check(JSON.stringify(actualComponents) === JSON.stringify(expectedComponents), 'exactly the approved 14 primitive Vue files exist')

const tokens = existsSync(tokenPath) ? readFileSync(tokenPath, 'utf8') : ''
for (const token of requiredSemanticTokens) check(tokens.includes(`${token}:`), `semantic token ${token} exists`)
for (const color of expectedPalette) check(tokens.includes(color), `approved palette color ${color} exists`)
check(tokens.includes("'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"), 'approved font stack exists')
check(tokens.includes('--app-shadow-1: 0 1px 3px rgba(24, 32, 48, .06)'), 'shadow level 1 is exact')
check(tokens.includes('--app-shadow-2: 0 8px 24px rgba(24, 32, 48, .10)'), 'shadow level 2 is exact')
check(tokens.includes('@media (prefers-reduced-motion: reduce)'), 'tokens support reduced motion')

const bannedImport = /(?:from\s+['"](?:@\/api|@\/router|@\/stores|vue-router|pinia|element-plus|ant-design-vue|vuetify|naive-ui|quasar|tailwindcss)|import\s+['"](?:vue-router|pinia|element-plus|ant-design-vue|vuetify|naive-ui|quasar|tailwindcss))/
const unapprovedColorLiteral = /#[0-9a-f]{3,8}\b|\b(?:rgb|rgba|hsl|hsla)\s*\(/i

for (const name of actualComponents) {
  const source = readFileSync(join(componentRoot, name), 'utf8')
  check(!bannedImport.test(source), `${name} has no business/router/store/UI-framework import`)
  check(!unapprovedColorLiteral.test(source), `${name} has no raw hex/rgb/hsl color literal`)
}

const iconButton = existsSync(join(componentRoot, 'AppIconButton.vue')) ? readFileSync(join(componentRoot, 'AppIconButton.vue'), 'utf8') : ''
check(/label:\s*string/.test(iconButton) && /:aria-label="label"/.test(iconButton), 'AppIconButton requires an accessible label')

for (const name of ['AppInput.vue', 'AppSelect.vue']) {
  const source = existsSync(join(componentRoot, name)) ? readFileSync(join(componentRoot, name), 'utf8') : ''
  check(source.includes('aria-invalid') && source.includes('aria-describedby'), `${name} associates validation and help text`)
  check(source.includes('40px'), `${name} has the approved default control height`)
}

const tabs = existsSync(join(componentRoot, 'AppTabs.vue')) ? readFileSync(join(componentRoot, 'AppTabs.vue'), 'utf8') : ''
check(tabs.includes('role="tablist"') && tabs.includes('aria-selected') && tabs.includes('ArrowRight') && tabs.includes('ArrowLeft'), 'AppTabs exposes ARIA and keyboard navigation')
check(tabs.includes('app-tabs__selected-mark'), 'AppTabs selected state is not color-only')

for (const name of ['AppDrawer.vue', 'AppModal.vue']) {
  const source = existsSync(join(componentRoot, name)) ? readFileSync(join(componentRoot, name), 'utf8') : ''
  check(source.includes('role="dialog"') && source.includes('aria-modal="true"'), `${name} exposes modal dialog semantics`)
  check(source.includes('useOverlayFocus') && source.includes('closeOnEscape'), `${name} uses focus handling and controlled Escape close`)
}

const skeleton = existsSync(join(componentRoot, 'AppSkeleton.vue')) ? readFileSync(join(componentRoot, 'AppSkeleton.vue'), 'utf8') : ''
check(skeleton.includes('prefers-reduced-motion: reduce'), 'AppSkeleton is reduced-motion aware')

const statusOutput = execFileSync('git', ['status', '--porcelain', '--untracked-files=all'], {
  cwd: repositoryRoot,
  encoding: 'utf8',
})
const changedPaths = statusOutput.split(/\r?\n/).filter(Boolean).map(line => line.slice(3).replaceAll('\\', '/'))
const allowed = changedPaths.every(path =>
  path.startsWith('rice-agent-frontend/src/design/') ||
  path === 'rice-agent-frontend/scripts/validate_design_system.mjs',
)
check(allowed, `changed files stay inside the P1 allowlist (${changedPaths.join(', ') || 'none'})`)

console.log(`P1 design contract checks: ${checks.length}`)
console.log(`P1 primitive count: ${actualComponents.length}`)
console.log(`P1 changed paths: ${changedPaths.length}`)

if (failures.length) {
  console.error('P1 design contract validation failed:')
  for (const failure of failures) console.error(`- ${failure}`)
  process.exit(1)
}

console.log('P1 design contract validation: PASS')
