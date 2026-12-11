import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(path, 'utf8')
const [assistantPage, sidebar, p8Capture, p8_1Capture] = await Promise.all([
  read('src/presentation/pages/assistant/AssistantPage.vue'),
  read('src/presentation/navigation/GlobalSidebar.vue'),
  read('tests/p8-final-sweep-capture.mjs'),
  read('tests/p8-1-mobile-composer-focus-capture.mjs'),
])

test('P8.1 mobile Assistant height reserves the accepted top context and bottom navigation inset', () => {
  assert.match(assistantPage, /height: calc\(100dvh - var\(--v2-top-context-height\) - var\(--v2-content-safe-bottom\)\)/)
})

test('P8.1 browser capture has a fail-closed Composer-to-bottom-nav geometry gate', () => {
  assert.match(p8_1Capture, /composerBottomNavIntersectionPx/)
  assert.match(p8_1Capture, /actionRowVisibleAboveNavRatio/)
  assert.match(p8_1Capture, /assistantGeometry\.composerBottomNavIntersectionPx !== 0 \|\| assistantGeometry\.actionRowVisibleAboveNavRatio !== 1/)
})

test('P8.1 normal screenshots explicitly return to default focus before capture', () => {
  assert.match(p8Capture, /prepareDefaultFocus/)
  assert.match(p8Capture, /focusState: 'DEFAULT'/)
  assert.match(p8_1Capture, /prepareDefaultFocus/)
  assert.match(p8_1Capture, /focusState: current\.focusState/)
})

test('P8.1 preserves keyboard focus-visible styling while active navigation remains route-driven', () => {
  assert.match(sidebar, /:focus-visible/)
  assert.match(sidebar, /global-sidebar__link--active::before/)
  assert.match(p8_1Capture, /KEYBOARD_FOCUS/)
})

test('P8.1 scope remains limited to Assistant geometry and capture focus evidence', () => {
  assert.doesNotMatch(p8_1Capture, /force.?run|RGB fallback|ADMIN override/i)
  assert.match(p8_1Capture, /visual-error-001/)
})
