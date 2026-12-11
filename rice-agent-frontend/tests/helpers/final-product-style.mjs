import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parse, NodeTypes } from '@vue/compiler-dom'
import { parse as parseSfc } from '@vue/compiler-sfc'

export const styleBaseline = JSON.parse(readFileSync(new URL('../fixtures/final-product-style-baseline.json', import.meta.url), 'utf8'))
const colors = source => [...new Set(source.match(/#[0-9a-f]{3,8}\b|rgba?\([^)]*\)|hsla?\([^)]*\)/gi) || [])].sort()

export function assertFrozenColors(source, files) {
  const allowed = new Set(files.flatMap(file => styleBaseline.files[file]?.colors || []))
  assert.deepEqual(colors(source).filter(color => !allowed.has(color)), [], 'New palette literals require product review')
}

// Vue template expressions can contain `>`; stripping HTML with a regex leaks
// attribute JavaScript into alleged visible copy. Inspect text nodes instead.
export function visibleTemplateText(source) {
  const template = parseSfc(source).descriptor.template?.content || ''
  const text = []
  const walk = node => {
    if (node.type === NodeTypes.TEXT) text.push(node.content)
    for (const child of node.children || []) walk(child)
  }
  walk(parse(template))
  return text.join(' ')
}
