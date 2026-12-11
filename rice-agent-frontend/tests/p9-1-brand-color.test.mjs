import { assertFrozenColors } from './helpers/final-product-style.mjs'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = file => readFile(file, 'utf8')
const tokens = await read('src/design/tokens.css')

const palette = Object.fromEntries([...tokens.matchAll(/(--app-palette-[\w-]+):\s*(#[0-9A-Fa-f]{6});/g)].map(match => [match[1], match[2]]))
const v2Colors = {}
for (const match of tokens.matchAll(/(--v2-color-[\w-]+):\s*(#[0-9A-Fa-f]{6});/g)) {
  if (!(match[1] in v2Colors)) v2Colors[match[1]] = match[2]
}
function luminance(hex) {
  const values = hex.slice(1).match(/../g).map(value => Number.parseInt(value, 16) / 255)
    .map(value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4)
  return .2126 * values[0] + .7152 * values[1] + .0722 * values[2]
}
function contrast(a, b) {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (light + .05) / (dark + .05)
}

test('1 canonical cyan-teal brand palette is complete', () => {
  const expected = ['#ECFBFA', '#D6F6F3', '#AFEAE6', '#79DCD6', '#45CAC3', '#20B6AF', '#149A94', '#107C77', '#11645F', '#124F4C']
  assert.deepEqual(expected.map((_, index) => palette[`--app-palette-brand-${[50, 100, 200, 300, 400, 500, 600, 700, 800, 900][index]}`]), expected)
})

test('2 primary and focus semantic aliases point to the brand family', () => {
  assert.equal(v2Colors['--v2-color-brand-primary'], '#00BEBD')
  assert.equal(v2Colors['--v2-color-brand-hover'], '#00AAA9')
  assert.equal(v2Colors['--v2-color-brand-active'], '#086F6E')
  assert.match(tokens, /--app-color-brand: var\(--v2-color-brand-primary\);/)
  assert.match(tokens, /--app-color-primary: var\(--v2-color-brand-primary\);/)
  assert.match(tokens, /--app-color-primary-hover: var\(--v2-color-brand-hover\);/)
  assert.match(tokens, /--app-color-primary-active: var\(--v2-color-brand-active\);/)
  assert.match(tokens, /--app-color-focus-ring: var\(--v2-color-brand-active\);/)
  assert.doesNotMatch(tokens, /--app-color-(?:brand|primary|focus-ring):[^;]*purple/)
})

test('3 AI semantic aliases remain purple and are separate from primary', () => {
  assert.equal(v2Colors['--v2-color-ai-accent'], '#756DE8')
  assert.match(tokens, /--app-color-ai: var\(--v2-color-ai-accent\);/)
  assert.match(tokens, /--app-color-ai-subtle: var\(--v2-color-ai-soft\);/)
  assert.match(tokens, /--app-color-ai-border: var\(--v2-color-ai-border\);/)
  assert.match(tokens, /--app-color-ai-text: var\(--v2-color-ai-accent\);/)
})

test('4 state roles remain semantic while data presentation is neutral', () => {
  assert.equal(palette['--app-palette-teal-500'], '#36A780')
  assert.equal(palette['--app-palette-teal-600'], '#268B6A')
  assert.equal(palette['--app-palette-blue-500'], '#5791E6')
  assert.equal(palette['--app-palette-blue-600'], '#407BD1')
  assert.match(tokens, /--app-color-success: var\(--v2-color-state-success\);/)
  assert.match(tokens, /--app-color-data: var\(--v2-color-data-primary\);/)
})

test('5 primary button, active navigation and disabled state consume semantic roles', async () => {
  const button = await read('src/design/components/AppButton.vue')
  const sidebar = await read('src/presentation/navigation/GlobalSidebar.vue')
  assert.match(button, /primary[^}]+background: var\(--app-color-primary\)[^}]+app-color-text-on-brand/)
  assert.match(button, /primary:hover[^}]+var\(--app-color-primary-hover\)/)
  assert.match(button, /primary:active[^}]+var\(--app-color-primary-active\)/)
  assert.match(button, /:disabled[^}]+app-color-surface-muted[^}]+app-color-text-muted/)
  assert.match(sidebar, /link--active[^}]+v2-color-selected-surface[^}]+v2-color-data-strong/)
  assert.match(sidebar, /link--active::before[^}]+v2-color-data-strong[^}]+v2-color-brand-primary/)
})

test('6 AI and prediction presentation consumes AI aliases', async () => {
  for (const file of [
    'src/presentation/components/assistant/AgentActionPlan.vue',
    'src/presentation/components/assistant/ConversationMessage.vue',
    'src/presentation/components/assistant/ExecutionCard.vue',
    'src/presentation/components/expert/PredictionToolWorkflow.vue',
    'src/presentation/components/results/PhenologyResultRenderer.vue',
  ]) assert.match(await read(file), /--(?:app-color-ai|v2-color-ai-accent)/)
})

test('7 product shell uses one neutral canvas instead of module backgrounds', async () => {
  const shell = await read('src/presentation/layouts/AppShell.vue')
  assert.match(shell, /app-shell[^}]+background: var\(--v2-color-bg-canvas\)/)
  assert.doesNotMatch(shell, /surface-(?:assistant|farm|result|expert)/)
  assert.match(tokens, /--surface-result: var\(--v2-color-object-surface\);/)
  assert.match(tokens, /--surface-expert: var\(--v2-color-bg-surface\);/)
})

test('8 deprecated module surfaces resolve to neutral, AI, or state semantics', () => {
  assert.match(tokens, /--surface-ai: var\(--v2-color-ai-soft\);/)
  assert.match(tokens, /--surface-farm: var\(--v2-color-workspace-business\);/)
  assert.match(tokens, /--surface-data: var\(--v2-color-bg-surface-secondary\);/)
  assert.match(tokens, /--surface-record: var\(--v2-color-state-warning-soft\);/)
  assert.match(tokens, /--surface-evidence: var\(--v2-color-evidence-paper\);/)
  assert.match(tokens, /--surface-error: var\(--v2-color-state-danger-soft\);/)
})

test('9 brand contrast gates pass', () => {
  const brand = v2Colors['--v2-color-brand-primary']
  const onBrand = v2Colors['--v2-color-text-on-brand']
  const active = v2Colors['--v2-color-brand-active']
  const brandSoft = v2Colors['--v2-color-selected-surface']
  const canvas = v2Colors['--v2-color-workspace-business']
  assert.ok(contrast(brand, onBrand) >= 4.5, `text on brand: ${contrast(brand, onBrand)}`)
  assert.ok(contrast(active, brandSoft) >= 4.5, `active navigation: ${contrast(active, brandSoft)}`)
  assert.ok(contrast(active, canvas) >= 3, `focus outline: ${contrast(active, canvas)}`)
})

test('10 presentation components introduce no unreviewed colors', async () => {
  const files = [
    'src/design/components/AppBadge.vue', 'src/design/components/AppButton.vue',
    'src/presentation/components/assistant/AgentActionPlan.vue', 'src/presentation/components/assistant/AssistantComposer.vue',
    'src/presentation/components/assistant/ConversationMessage.vue', 'src/presentation/components/assistant/ExecutionCard.vue',
    'src/presentation/components/expert/PredictionToolWorkflow.vue', 'src/presentation/components/expert/ToolHeader.vue',
    'src/presentation/components/results/PhenologyResultRenderer.vue', 'src/presentation/layouts/AppShell.vue',
    'src/presentation/pages/assistant/AssistantPage.vue', 'src/presentation/pages/expert/ExpertIndexPage.vue',
  ]
  const combined = (await Promise.all(files.map(read))).join('\n')
  assertFrozenColors(combined, files)
})
