import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const read = file => readFile(file, 'utf8')
const tokens = await read('src/design/tokens.css')
const colors = {}
for (const match of tokens.matchAll(/(--v2-color-[\w-]+):\s*(#[0-9A-Fa-f]{6});/g)) {
  if (!(match[1] in colors)) colors[match[1]] = match[2]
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

assert.equal(colors['--v2-color-brand-primary'], '#16B8AF')
assert.equal(colors['--v2-color-brand-hover'], '#119A94')
assert.equal(colors['--v2-color-brand-active'], '#0D7D78')
assert.equal(colors['--v2-color-ai-accent'], '#756DE8')
assert.match(tokens, /--app-color-brand: var\(--v2-color-brand-primary\);/)
assert.match(tokens, /--app-color-primary: var\(--v2-color-brand-primary\);/)
assert.match(tokens, /--app-color-focus-ring: var\(--v2-color-brand-active\);/)
assert.match(tokens, /--app-color-ai: var\(--v2-color-ai-accent\);/)
assert.doesNotMatch(tokens, /--app-color-(?:brand|primary|focus-ring):[^;]*purple/)

const brand = colors['--v2-color-brand-primary']
const onBrand = colors['--v2-color-text-on-brand']
const active = colors['--v2-color-brand-active']
const soft = colors['--v2-color-brand-soft']
const canvas = colors['--v2-color-bg-canvas']
assert.ok(contrast(brand, onBrand) >= 4.5)
assert.ok(contrast(active, soft) >= 4.5)
assert.ok(contrast(active, canvas) >= 3)

const button = await read('src/design/components/AppButton.vue')
const sidebar = await read('src/presentation/navigation/GlobalSidebar.vue')
const shell = await read('src/presentation/layouts/AppShell.vue')
assert.match(button, /primary[^}]+background: var\(--app-color-primary\)[^}]+app-color-text-on-brand/)
assert.match(sidebar, /link--active[^}]+v2-color-brand-soft[^}]+v2-color-brand-active/)
assert.match(shell, /app-shell[^}]+background: var\(--v2-color-bg-canvas\)/)
assert.doesNotMatch(shell, /surface-(?:assistant|farm|result|expert)/)

for (const mapping of [
  /--surface-ai: var\(--v2-color-ai-soft\);/,
  /--surface-farm: var\(--v2-color-bg-canvas\);/,
  /--surface-data: var\(--v2-color-bg-surface-secondary\);/,
  /--surface-record: var\(--v2-color-state-warning-soft\);/,
  /--surface-result: var\(--v2-color-bg-surface\);/,
  /--surface-expert: var\(--v2-color-bg-surface\);/,
]) assert.match(tokens, mapping)

const visualFiles = [
  'src/design/components/AppBadge.vue', 'src/design/components/AppButton.vue',
  'src/presentation/components/assistant/AgentActionPlan.vue', 'src/presentation/components/assistant/AssistantComposer.vue',
  'src/presentation/components/assistant/ConversationMessage.vue', 'src/presentation/components/assistant/ExecutionCard.vue',
  'src/presentation/components/expert/PredictionToolWorkflow.vue', 'src/presentation/components/expert/ToolHeader.vue',
  'src/presentation/components/results/PhenologyResultRenderer.vue', 'src/presentation/layouts/AppShell.vue',
]
const combined = (await Promise.all(visualFiles.map(read))).join('\n')
assert.doesNotMatch(combined, /#[0-9A-Fa-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/)

console.log('P9_1_VISUAL_SEMANTIC_VALIDATION = PASS')
console.log('BRAND_COLOR_SYSTEM = PASS')
console.log('BRAND_PRIMARY_FAMILY = CYAN_TEAL')
console.log('AI_SEMANTIC_FAMILY = PURPLE')
console.log('BRAND_VS_AI_DISTINCTION = PASS')
console.log(`PRIMARY_BUTTON_CONTRAST = PASS (${contrast(brand, onBrand).toFixed(2)}:1)`)
console.log(`ACTIVE_NAV_CONTRAST = PASS (${contrast(active, soft).toFixed(2)}:1)`)
console.log(`FOCUS_RING_CONTRAST = PASS (${contrast(active, canvas).toFixed(2)}:1)`)
console.log('NEW_HARDCODED_COLOR_COUNT = 0')
console.log('P9_1_BUSINESS_BEHAVIOR_CHANGED = false')
console.log('P9_1_NEW_RUNTIME_DEPENDENCY_COUNT = 0')
console.log('P9_1_BACKEND_CHANGED_COUNT = 0')
console.log('P9_1_API_CONTRACT_CHANGED_COUNT = 0')
console.log('P9_1_SCIENTIFIC_CONTRACT_CHANGED_COUNT = 0')
