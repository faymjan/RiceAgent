import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('..', import.meta.url))
const read = path => readFile(join(root, path), 'utf8')
const [shell, sidebar] = await Promise.all([
  read('src/presentation/layouts/AppShell.vue'),
  read('src/presentation/navigation/GlobalSidebar.vue'),
])

test('P1.2 1024 keeps a persistent compact sidebar while 768 and below use compact shell controls', () => {
  assert.match(sidebar, /@media \(min-width: 769px\) and \(max-width: 1439px\)[\s\S]*v2-navigation-compact/)
  assert.doesNotMatch(sidebar, /@media \(min-width: 768px\) and \(max-width: 1024px\)/)
  assert.match(shell, /@media \(max-width: 768px\)[\s\S]*app-shell__navigation-trigger \{ display: inline-flex; \}/)
  assert.match(shell, /@media \(max-width: 768px\)[\s\S]*padding-bottom: var\(--v2-content-safe-bottom\)/)
})

test('P1.2 compact controls are light glyph affordances with accessible targets', () => {
  assert.match(shell, /class="app-shell__navigation-trigger"\s+variant="ghost"\s+label="打开全局导航"/)
  assert.match(shell, /\.app-shell__context-action \{ background: transparent; border-color: transparent; border-radius: 0;[\s\S]*min-width: var\(--v2-touch-target-min\)/)
  assert.doesNotMatch(shell, /Arrow(?:Left|Right|Up|Down)/)
})

test('P1.2 mobile bottom nav uses one deep-blue top indicator without a selected pill', () => {
  assert.match(sidebar, /global-sidebar__link--active \{ background: transparent; box-shadow: none; color: var\(--v2-color-data-strong\) !important; \}/)
  assert.match(sidebar, /global-sidebar__link--active::before \{ background: var\(--v2-color-data-strong\); bottom: auto; height: 2px;[\s\S]*width: 64px; \}/)
  assert.doesNotMatch(sidebar, /global-sidebar__link--active \{[^}]*border-radius: var\(--v2-radius-pill\)/)
  assert.match(sidebar, /:aria-current="activeKey === item\.key \? 'page' : undefined"/)
})
