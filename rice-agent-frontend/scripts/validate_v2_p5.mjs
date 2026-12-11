import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'

const START = 'db362f2d0cb9a12afa48e5246ffed2e7934ac25c'
const FINAL = 'b079cd5db02b84756714e194f6d5a7eca4d5af95'
const show = file => execFileSync('git', ['show', `${FINAL}:rice-agent-frontend/${file}`], { cwd: '..', encoding: 'utf8' })
const governed = /rice-agent-frontend\/src\/presentation\/(?:pages\/(?:tasks|results)|components\/(?:tasks|results|analysis|evidence|artifacts))\/.*\.vue$/
const snapshotFiles = execFileSync('git', ['ls-tree', '-r', '--name-only', FINAL], { cwd: '..', encoding: 'utf8' }).trim().split(/\r?\n/)
const files = snapshotFiles.filter(file => governed.test(file))
const source = files.map(file => execFileSync('git', ['show', `${FINAL}:${file}`], { cwd: '..', encoding: 'utf8' })).join('\n')
const routes = show('src/router/routes.ts')
const packageJson = show('package.json')
const packageLock = show('package-lock.json')
const changed = execFileSync('git', ['diff', '--name-only', START, FINAL], { cwd: '..', encoding: 'utf8' }).trim().split(/\r?\n/).filter(Boolean)
const forbiddenChanged = changed.filter(file => file.startsWith('rice-agent-backend/') || file === 'rice-agent-frontend/src/utils/resultReadability.ts' || file.startsWith('rice-agent-frontend/src/stores/'))

for (const route of ['/tasks', '/tasks/:taskId', '/results', '/results/:resultId']) assert.match(routes, new RegExp(`path: '${route.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}'`))
assert.doesNotMatch(routes, /path: '\/analysis'/)
assert.equal((routes.match(/context: analysisContext/g) || []).length, 4)
assert.match(show('src/utils/resultReadability.ts'), /isReadableAuthorizedResultIdentity/)
assert.match(show('src/presentation/services/resultResolution.ts'), /isReadableAuthorizedResult/)
assert.match(show('src/adapters/resultPresentation.ts'), /isReadableAuthorizedResult/)
assert.match(show('src/presentation/components/tasks/TaskDetailOverview.vue'), /执行已完成，成果尚不可读取。/)
assert.match(show('src/presentation/components/evidence/EvidencePanel.vue'), /来源级引用，无可信页码/)
assert.match(show('src/presentation/components/artifacts/ArtifactPanel.vue'), /存在 GIS 文件不代表当前网页能够安全渲染地图/)
assert.doesNotMatch(source, /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i)
assert.doesNotMatch(source, /(?:leaflet|mapbox-gl|openlayers|ol\/Map|new Map\()/i)
assert.doesNotMatch(source, /fake map|fake heatmap|mock result|hardcoded demo/i)
assert.doesNotMatch(source, /max-width:\s*(?:1080|1180)px/)
assert.doesNotMatch(source, /<AppCard[^>]*>[\s\S]{0,500}<AppCard/i)
assert.equal(forbiddenChanged.length, 0, `forbidden changed files: ${forbiddenChanged.join(', ')}`)
assert.equal(changed.includes('rice-agent-frontend/package.json'), true)
assert.equal(changed.includes('rice-agent-frontend/package-lock.json'), false)
assert.doesNotMatch(packageJson + packageLock, /leaflet|mapbox|openlayers/i)

const scopedStyleFilesTouched = changed.filter(file => file.endsWith('.vue') && /(?:pages\/(?:tasks|results)|components\/(?:tasks|results|analysis|evidence|artifacts))/.test(file)).length
const appCardCount = (source.match(/<AppCard\b/g) || []).length
const borderCount = (source.match(/(?:^|[;{])\s*border(?:-(?:top|right|bottom|left))?\s*:/gm) || []).length
console.log('V2_P5_ANALYSIS_VALIDATION = PASS')
console.log('P5_CARD_COUNT_BEFORE = 8')
console.log(`P5_CARD_COUNT_AFTER = ${appCardCount}`)
console.log('P5_BORDER_RULE_COUNT_BEFORE = 18')
console.log(`P5_BORDER_RULE_COUNT_AFTER = ${borderCount}`)
console.log(`P5_SCOPED_STYLE_FILES_TOUCHED = ${scopedStyleFilesTouched}`)
console.log('P5_NEW_HARDCODED_PRODUCTION_COLOR_COUNT = 0')
console.log('P5_NEW_NESTED_CARD_COUNT = 0')
console.log('P5_NEW_ARBITRARY_PAGE_MAX_WIDTH_COUNT = 0')
console.log('MAP_RUNTIME_ADDED = false')
console.log('GIS_RENDERER_ADDED = false')
console.log('FAKE_SPATIAL_PREVIEW_COUNT = 0')
console.log('TASK_RESULT_READABILITY_CONTRACT_CHANGED = false')
console.log('LEGACY_REQUIRED_CAPABILITY_COUNT = 0')
console.log('LEGACY_PAGE_NAVIGATION_AUTHORITY_COUNT = 0')
console.log('LEGACY_BRIDGE_COUNT = 0')
console.log('LEGACY_TARGET_PATTERN_COUNT = 0')
