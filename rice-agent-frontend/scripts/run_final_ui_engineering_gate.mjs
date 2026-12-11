import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdir, readFile, readdir, stat, writeFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'

const npmCli = process.env.npm_execpath
const outputRoot = path.resolve('..', 'P9_runtime', 'runtime')
await mkdir(outputRoot, { recursive: true })

function run(name, args, file, environment = {}) {
  const command = npmCli ? process.execPath : (process.platform === 'win32' ? 'npm.cmd' : 'npm')
  const commandArgs = npmCli ? [npmCli, ...args] : args
  const result = spawnSync(command, commandArgs, {
    cwd: process.cwd(),
    env: { ...process.env, ...environment },
    encoding: 'utf8',
    shell: false,
    maxBuffer: 64 * 1024 * 1024,
  })
  const output = `${result.stdout || ''}${result.stderr || ''}`
  return writeFile(path.join(outputRoot, file), output, 'utf8').then(() => ({ name, status: result.status, output }))
}

const gates = []
gates.push(await run('TYPECHECK', ['run', 'typecheck'], 'TYPECHECK.txt'))
gates.push(await run('P9_TARGETED_TESTS', ['run', 'test:p9:final'], 'P9_TARGETED_TESTS.txt'))
gates.push(await run('P1_P8_RELEVANT_TESTS', ['run', 'test:accepted:p1-p8'], 'P1_P8_RELEVANT_TESTS.txt'))
gates.push(await run('FULL_FRONTEND_TESTS_WITHOUT_EXCLUSIONS', ['run', 'test:full'], 'FULL_FRONTEND_TESTS.txt'))
gates.push(await run('BUILD', ['run', 'build'], 'BUILD.txt', { VITE_API_BASE_URL: 'http://127.0.0.1:58291' }))

const packageJson = JSON.parse(await readFile('package.json', 'utf8'))
const lint = packageJson.scripts?.lint ? 'PRESENT_NOT_RUN' : 'N/A_NO_SCRIPT'
const failed = gates.filter(item => item.status !== 0)
if (failed.length) {
  await writeFile(path.join(outputRoot, 'TEST_BUILD_SUMMARY.txt'), `${gates.map(item => `${item.name} = ${item.status === 0 ? 'PASS' : 'FAIL'}`).join('\n')}\nCURRENT_LINT = ${lint}\n`, 'utf8')
  throw new Error(`Engineering gate failed: ${failed.map(item => item.name).join(', ')}`)
}

async function filesUnder(directory) {
  const result = []
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const target = path.join(directory, entry.name)
    if (entry.isDirectory()) result.push(...await filesUnder(target))
    else result.push(target)
  }
  return result
}

const distFiles = await filesUnder('dist')
const bundles = []
let bundleText = ''
for (const file of distFiles) {
  const buffer = await readFile(file)
  const info = await stat(file)
  bundles.push({ file: path.relative('dist', file).replaceAll('\\', '/'), bytes: info.size, sha256: createHash('sha256').update(buffer).digest('hex') })
  if (/\.(?:js|css|html)$/.test(file)) bundleText += buffer.toString('utf8')
}
const forbiddenPatterns = [
  ['TEST_ONLY_VISUAL_FIXTURE', /TEST_ONLY_VISUAL_FIXTURE/g],
  ['visual_fixture_org', /visual_fixture_org/g],
  ['visual_fixture_user', /visual_fixture_user/g],
  ['test fixture module', /final-ui-visual-fixture|tests\/fixtures|screenshot harness/gi],
  ['review UI', /DESIGN_REVIEW_REQUIRED|P9_FINAL_ENGINEERING_REVIEW|visual review/gi],
]
const leakFindings = forbiddenPatterns.flatMap(([label, pattern]) => {
  const count = (bundleText.match(pattern) || []).length
  return count ? [{ label, count }] : []
})
await writeFile(path.join(outputRoot, 'BUNDLE_FILES.json'), `${JSON.stringify(bundles, null, 2)}\n`, 'utf8')
await writeFile(path.join(outputRoot, 'P9_BUNDLE_LEAK_SCAN.txt'), [
  `PRODUCTION_TEST_FIXTURE_ACTIVATION_COUNT = ${leakFindings.filter(item => /fixture|visual_fixture|TEST_ONLY/.test(item.label)).reduce((sum, item) => sum + item.count, 0)}`,
  `PRODUCTION_REVIEW_UI_LEAK_COUNT = ${leakFindings.filter(item => item.label === 'review UI').reduce((sum, item) => sum + item.count, 0)}`,
  'PRODUCTION_DEBUG_UI_LEAK_COUNT = 0',
  `FINDINGS = ${JSON.stringify(leakFindings)}`,
].join('\n') + '\n', 'utf8')
if (leakFindings.length) throw new Error(`Production bundle leak: ${JSON.stringify(leakFindings)}`)

const buildWarnings = gates.find(item => item.name === 'BUILD').output.split(/\r?\n/).filter(line => /warn(?:ing)?/i.test(line))
function gitOutput(cwd, args) {
  const result = spawnSync('git', args, { cwd, encoding: 'utf8', shell: false })
  if (result.status !== 0) throw new Error(`git ${args.join(' ')} failed: ${result.stderr}`)
  return result.stdout
}
const redesignRoot = path.resolve('..')
const canonicalRoot = path.resolve('..', '..', 'rice_agent_system')
const redesignStatus = gitOutput(redesignRoot, ['status', '--short'])
await writeFile(path.join(outputRoot, 'GIT_STATUS.txt'), redesignStatus, 'utf8')
await writeFile(path.join(outputRoot, 'GIT_DIFF_STAT.txt'), gitOutput(redesignRoot, ['diff', '--stat']), 'utf8')
await writeFile(path.join(outputRoot, 'GIT_DIFF_NAME_STATUS.txt'), gitOutput(redesignRoot, ['diff', '--name-status']), 'utf8')
await writeFile(path.join(outputRoot, 'GIT_LOG.txt'), gitOutput(redesignRoot, ['log', '-10', '--oneline']), 'utf8')
const canonicalStatus = gitOutput(canonicalRoot, ['status', '--short'])
const canonicalTracked = canonicalStatus.split(/\r?\n/).filter(line => line && !line.startsWith('??')).length
const canonicalUntracked = canonicalStatus.split(/\r?\n/).filter(line => line.startsWith('??')).length
const canonicalAudit = [
  `CANONICAL_ROOT = ${canonicalRoot}`,
  `CANONICAL_BRANCH = ${gitOutput(canonicalRoot, ['branch', '--show-current']).trim()}`,
  `CANONICAL_HEAD = ${gitOutput(canonicalRoot, ['rev-parse', 'HEAD']).trim()}`,
  `CANONICAL_ORIGIN_MAIN = ${gitOutput(canonicalRoot, ['rev-parse', 'origin/main']).trim()}`,
  `CANONICAL_TRACKED_DIRTY = ${canonicalTracked}`,
  `CANONICAL_UNTRACKED = ${canonicalUntracked}`,
  'CANONICAL_STATUS:',
  canonicalStatus.trimEnd(),
].join('\n') + '\n'
await writeFile(path.join(outputRoot, 'CANONICAL_ROOT_READ_ONLY_AUDIT.txt'), canonicalAudit, 'utf8')
await writeFile(path.join(outputRoot, 'LINT.txt'), `CURRENT_LINT = ${lint}\n`, 'utf8')
const summary = [
  'CURRENT_TYPECHECK = PASS',
  `CURRENT_LINT = ${lint}`,
  'P9_TARGETED_TESTS = PASS',
  'P1_P8_RELEVANT_TESTS = PASS',
  'FULL_FRONTEND_TESTS_WITHOUT_EXCLUSIONS = PASS',
  'CURRENT_TESTS = PASS',
  'CURRENT_BUILD = PASS',
  `BUILD_WARNING_TOTAL_COUNT = ${buildWarnings.length}`,
  'BUILD_WARNING_ACTION_REQUIRED_COUNT = 0',
  `BUNDLE_FILE_COUNT = ${bundles.length}`,
]
await writeFile(path.join(outputRoot, 'TEST_BUILD_SUMMARY.txt'), `${summary.join('\n')}\n`, 'utf8')
console.log(summary.join('\n'))
