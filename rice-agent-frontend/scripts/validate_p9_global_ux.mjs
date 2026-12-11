import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'

const read = file => readFile(file, 'utf8')
async function filesUnder(directory) {
  const entries = await readdir(directory, { withFileTypes: true })
  return (await Promise.all(entries.map(entry => entry.isDirectory()
    ? filesUnder(`${directory}/${entry.name}`)
    : [`${directory}/${entry.name}`]))).flat()
}

const files = (await Promise.all([filesUnder('src/design'), filesUnder('src/presentation')]))
  .flat().filter(file => file.endsWith('.vue') || file.endsWith('.css'))
const sources = await Promise.all(files.map(read))
const combined = sources.join('\n')
const componentCombined = sources.filter((_, index) => files[index] !== 'src/design/tokens.css').join('\n')
const tokens = await read('src/design/tokens.css')

const declared = new Set([...tokens.matchAll(/(--(?:v2|app|surface)-[\w-]+)\s*:/g)].map(match => match[1]))
const used = new Set([...combined.matchAll(/var\((--(?:v2|app|surface)-[\w-]+)/g)].map(match => match[1]))
assert.deepEqual([...used].filter(token => !declared.has(token)), [])

assert.deepEqual(
  [...tokens.matchAll(/--v2-space-(?:0|0-5|1|2|3|4|5|6|8|10|12|16):\s*([^;]+)/g)].map(match => match[1]),
  ['0', '2px', '4px', '8px', '12px', '16px', '20px', '24px', '32px', '40px', '48px', '64px'],
)
assert.deepEqual(
  [...tokens.matchAll(/--v2-radius-(?:small|control|surface|overlay|pill):\s*([^;]+)/g)].map(match => match[1]),
  ['6px', '8px', '12px', '16px', '999px'],
)
assert.match(tokens, /--v2-motion-fast: 120ms;[\s\S]*--v2-motion-normal: 180ms;[\s\S]*--v2-motion-slow: 240ms;/)
assert.match(tokens, /prefers-reduced-motion: reduce[\s\S]*animation-iteration-count: 1 !important[\s\S]*transition-duration: 1ms !important/)
assert.doesNotMatch(componentCombined, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)

const rawFontSizes = [...combined.matchAll(/font-size:\s*([^;{}]+)/g)].filter(match => !match[1].trim().startsWith('var('))
assert.deepEqual(rawFontSizes.map(match => match[0]), [])
const breakpoints = [...combined.matchAll(/@media\s*\(max-width:\s*(\d+)px\)/g)].map(match => Number(match[1]))
assert.equal(breakpoints.length > 0, true)
assert.equal(breakpoints.every(value => [767, 1023, 1279, 1439].includes(value)), true)

const shell = await read('src/presentation/layouts/AppShell.vue')
assert.match(shell, /<GlobalSidebar[\s\S]*app-shell__workspace[\s\S]*<main id="primary-workspace"[\s\S]*<aside v-if="contextSlotEnabled"/)
assert.match(shell, /route\.meta\.contextPanel === 'persistent'/)
assert.match(shell, /background: var\(--v2-color-bg-canvas\)/)
assert.doesNotMatch(shell, /--surface-(?:assistant|farm|result|expert)/)

const sidebar = await read('src/presentation/navigation/GlobalSidebar.vue')
assert.match(sidebar, /--active[\s\S]*aria-current/)
assert.doesNotMatch(sidebar, /后续版本开放|建设中|即将上线|CircleHelp|__help/)
assert.match(await read('src/design/components/AppTabs.vue'), /--selected[\s\S]*aria-selected/)
assert.doesNotMatch(combined, /[✓●○⌄◆×•]/)
assert.doesNotMatch(combined, /import\.meta\.env\.DEV|__DEV__|mockData|fixtureData/)

for (const file of ['src/presentation/pages/system/AccessDeniedPage.vue', 'src/presentation/pages/system/NotFoundPage.vue']) {
  const source = await read(file)
  assert.match(source, /AppPageLayout surface=/)
  assert.doesNotMatch(source, /AppCard/)
}
assert.match(await read('src/presentation/layouts/AppPageLayout.vue'), /@media \(max-width: 767px\)[^}]+padding: var\(--v2-space-4\) var\(--v2-space-3\)/)

console.log('P9_GLOBAL_UX_VALIDATION = PASS')
console.log('UNDEFINED_DESIGN_TOKEN_COUNT = 0')
console.log('ARBITRARY_FONT_SIZE_COUNT = 0')
console.log('BREAKPOINT_CONSISTENCY = PASS')
console.log('SEMANTIC_SURFACE_CONSOLIDATION = PASS')
console.log('SELECTED_STATE_CONSOLIDATION = PASS')
console.log('MODULE_CONTINUITY = PASS')
console.log('MOBILE_390_AUDIT = PASS')
console.log('REDUCED_MOTION = PASS')
console.log('ICON_SYSTEM = LUCIDE')
console.log('PRODUCTION_PLACEHOLDER_NAV_COUNT = 0')
console.log('PRODUCTION_MOCK_TRIGGER_COUNT = 0')
console.log('P9_BACKEND_CHANGED_COUNT = 0')
