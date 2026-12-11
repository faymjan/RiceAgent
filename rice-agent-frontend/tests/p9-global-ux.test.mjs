import { assertFrozenColors, styleBaseline } from './helpers/final-product-style.mjs'
import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import test from 'node:test'

const read = file => readFile(file, 'utf8')
async function filesUnder(directory) {
  const entries = await readdir(directory, { withFileTypes: true })
  return (await Promise.all(entries.map(entry => entry.isDirectory() ? filesUnder(`${directory}/${entry.name}`) : [`${directory}/${entry.name}`]))).flat()
}
const files = (await Promise.all([filesUnder('src/design'), filesUnder('src/presentation')])).flat().filter(file => file.endsWith('.vue') || file.endsWith('.css'))
const sources = await Promise.all(files.map(read))
const combined = sources.join('\n')
const componentCombined = sources.filter((_, index) => files[index] !== 'src/design/tokens.css').join('\n')
const tokens = await read('src/design/tokens.css')

test('1 every app and semantic surface token reference is declared', () => {
  const declared = new Set([...tokens.matchAll(/(--(?:v2|app|surface)-[\w-]+)\s*:/g)].map(match => match[1]))
  const used = new Set([...combined.matchAll(/var\((--(?:v2|app|surface)-[\w-]+)/g)].map(match => match[1]))
  assert.deepEqual([...used].filter(token => !declared.has(token)), [])
})

test('2 spacing, radius, shadow and motion scales remain canonical', () => {
  assert.deepEqual([...tokens.matchAll(/--v2-space-(?:0|0-5|1|2|3|4|5|6|8|10|12|16):\s*([^;]+)/g)].map(match => match[1]), ['0', '2px', '4px', '8px', '12px', '16px', '20px', '24px', '32px', '40px', '48px', '64px'])
  assert.deepEqual([...tokens.matchAll(/--v2-radius-(?:small|control|surface|overlay|pill):\s*([^;]+)/g)].map(match => match[1]), ['6px', '8px', '12px', '16px', '999px'])
  assert.deepEqual(new Set([...tokens.matchAll(/--v2-shadow-(none|raised|overlay):/g)].map(match => match[1])), new Set(['none', 'raised', 'overlay']))
  assert.match(tokens, /--v2-motion-fast: 120ms;[\s\S]*--v2-motion-normal: 180ms;[\s\S]*--v2-motion-slow: 240ms;/)
  assert.match(tokens, /--app-space-1: var\(--v2-space-1\);[\s\S]*--app-radius-2: var\(--v2-radius-control\);[\s\S]*--app-shadow-2: var\(--v2-shadow-overlay\);/)
})

test('3 shared typography uses tokens and accepted V5 professional optical sizes stay exactly bounded', () => {
  for (let index = 0; index < files.length; index++) {
    const values = [...sources[index].matchAll(/font-size:\s*([^;{}]+)/g)].map(m => m[1].trim()).filter(v => !v.startsWith('var('))
    const allowed = new Set(styleBaseline.files[files[index]]?.sizes || [])
    assert.deepEqual(values.filter(v => !allowed.has(v)), [], files[index])
  }
})

test('4 visual code introduces no unreviewed palette colors', () => {
  files.forEach((file, index) => assertFrozenColors(sources[index], [file]))
})

test('5 responsive rules use only reviewed breakpoints', () => {
  files.forEach((file, index) => {
    const allowed = new Set(styleBaseline.files[file]?.breakpoints || [])
    const values = [...sources[index].matchAll(/@media\s*\(max-width:\s*(\d+)px\)/g)].map(m => Number(m[1]))
    assert.deepEqual(values.filter(v => !allowed.has(v)), [], file)
  })
})

test('6 reduced motion stops repeated animation and transitions', () => {
  assert.match(tokens, /prefers-reduced-motion: reduce[\s\S]*animation-iteration-count: 1 !important[\s\S]*transition-duration: 1ms !important/)
})

test('7 AppShell owns the unified workspace and context-slot hierarchy', async () => {
  const shell = await read('src/presentation/layouts/AppShell.vue')
  assert.match(shell, /<GlobalSidebar[\s\S]*app-shell__workspace[\s\S]*<main id="primary-workspace"[\s\S]*app-shell__top-context[\s\S]*<AppSidecarShell v-if="contextSlotEnabled"/)
  assert.match(shell, /route\.meta\.contextPanel === 'persistent'/)
  assert.match(shell, /background: var\(--v2-color-bg-canvas\)/)
  assert.doesNotMatch(shell, /--surface-(?:assistant|farm|result|expert)/)
})

test('8 selected navigation, conversations and tabs use semantic and ARIA states', async () => {
  const sidebar = await read('src/presentation/navigation/GlobalSidebar.vue')
  const conversations = await read('src/presentation/components/assistant/ConversationSidebar.vue')
  const tabs = await read('src/design/components/AppTabs.vue')
  assert.match(sidebar, /--active[\s\S]*aria-current/)
  assert.match(conversations, /--active[\s\S]*aria-current/)
  assert.match(tabs, /--selected[\s\S]*aria-selected/)
})

test('9 production navigation contains no placeholder entry', async () => {
  const sidebar = await read('src/presentation/navigation/GlobalSidebar.vue')
  assert.doesNotMatch(sidebar, /后续版本开放|建设中|即将上线|CircleHelp|__help/)
})

test('10 icons are Lucide-backed without mixed control glyphs', () => {
  assert.doesNotMatch(combined, /[✓●○⌄◆×•]/)
})

test('11 core metric groups avoid nested mini-cards', async () => {
  const fieldOverview = await read('src/presentation/components/fields/FieldOverview.vue')
  assert.match(fieldOverview, /field-overview__summary dl/)
  assert.doesNotMatch(fieldOverview, /<AppCard/)
  for (const file of ['src/presentation/components/tasks/TaskDetailOverview.vue', 'src/presentation/components/results/ResultCard.vue', 'src/presentation/components/assistant/AssistantResultCard.vue']) {
    const source = await read(file)
    assert.match(source, /border-left: 1px solid var\(--app-color-border\)/)
  }
})

test('12 system states avoid redundant card wrappers', async () => {
  const accessDenied = await read('src/presentation/pages/system/AccessDeniedPage.vue')
  const notFound = await read('src/presentation/pages/system/NotFoundPage.vue')
  assert.match(accessDenied, /EntryExperienceShell tone="attention"/)
  assert.match(notFound, /AppPageLayout surface=/)
  assert.doesNotMatch(`${accessDenied}\n${notFound}`, /AppCard/)
})

test('13 mobile shared layout uses the frozen 20px by 16px page padding', async () => {
  assert.match(await read('src/presentation/layouts/AppPageLayout.vue'), /@media \(max-width: 767px\)[^}]+padding: var\(--v2-space-5\) var\(--v2-space-4\)/)
})

test('14 no production mock trigger is added', () => {
  assert.doesNotMatch(combined, /import\.meta\.env\.DEV|__DEV__|mockData|fixtureData/)
})
