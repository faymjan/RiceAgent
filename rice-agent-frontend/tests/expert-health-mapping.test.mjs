import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const source = await readFile('src/presentation/config/expertToolConfigs.ts', 'utf8')
const healthSource = await readFile('src/presentation/composables/useExpertHealth.ts', 'utf8')

for (const algorithmKey of [
  'cultivation',
  'phenology',
  'rgb_fertilization',
  'multispectral_fertilization',
  'satellite_fertilization',
]) {
  test(`Expert health lookup uses the canonical registry key for ${algorithmKey}`, () => {
    const escaped = algorithmKey.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    assert.match(
      source,
      new RegExp(`algorithmKey: '${escaped}'[\\s\\S]*?serviceKey: '${escaped}'`),
    )
  })
}

test('health UI still fails closed when a canonical provider report is absent', () => {
  assert.match(healthSource, /healthServices\.find\(item => item\.key === config\.serviceKey\)/)
  assert.match(healthSource, /mapExpertAvailability\(config, metadata, service\)/)
})
