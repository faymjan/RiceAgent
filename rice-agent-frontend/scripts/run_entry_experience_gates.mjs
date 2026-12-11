import { spawnSync } from 'node:child_process'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'

const outputRoot = path.resolve('..', 'entry_experience_runtime', 'gates')
await mkdir(outputRoot, { recursive: true })

async function run(name, command, args, cwd, environment = {}) {
  const result = spawnSync(command, args, {
    cwd,
    env: { ...process.env, ...environment },
    encoding: 'utf8',
    shell: false,
    maxBuffer: 64 * 1024 * 1024,
  })
  const output = `${result.stdout || ''}${result.stderr || ''}${result.error ? `${result.error.stack || result.error}\n` : ''}`
  await writeFile(path.join(outputRoot, `${name}.txt`), output, 'utf8')
  return { name, status: result.status ?? 1 }
}

const frontend = process.cwd()
const backend = path.resolve('..', 'rice-agent-backend')
const npmCli = process.env.npm_execpath
const npm = npmCli ? process.execPath : (process.platform === 'win32' ? 'npm.cmd' : 'npm')
const npmArgs = args => npmCli ? [npmCli, ...args] : args
const results = []
results.push(await run('TYPECHECK', npm, npmArgs(['run', 'typecheck']), frontend))
results.push(await run('ENTRY_AUTH_ROUTER_TARGETED', npm, npmArgs(['run', 'test:entry']), frontend))
results.push(await run('FULL_FRONTEND_TESTS', npm, npmArgs(['run', 'test:full']), frontend))
results.push(await run('BUILD', npm, npmArgs(['run', 'build']), frontend, { VITE_API_BASE_URL: 'http://127.0.0.1:58291' }))
if (results.at(-1).status === 0) {
  results.push(await run('ENTRY_PRODUCTION_DIST_SMOKE', npm, npmArgs(['run', 'runtime:entry']), frontend))
  results.push(await run('V5_GLOBAL_RUNTIME_REGRESSION', npm, npmArgs(['run', 'runtime:p9']), frontend, {
    FINAL_UI_RUNTIME_OUTPUT_ROOT: path.join(outputRoot, 'v5-runtime'),
  }))
}
results.push(await run('BACKEND_AUTH_CONTRACT', 'python', ['-m', 'pytest', 'tests/test_trusted_session_auth.py', '-q'], backend))

const capture = JSON.parse(await readFile(path.resolve('..', 'entry_experience_runtime', 'final', 'ENTRY_CAPTURE_MANIFEST.json'), 'utf8'))
const visualMetrics = {
  scenarios: capture.summary.scenarioCount,
  unexpectedConsoleErrors: capture.summary.unexpectedConsoleErrorCount,
  pageErrors: capture.summary.pageErrorCount,
  horizontalOverflow: capture.summary.horizontalOverflowCount,
  missingLabels: capture.summary.missingLabelCount,
  smallTouchTargets: capture.summary.smallTouchTargetCount,
  rawAuthErrors: capture.summary.rawAuthErrorCount,
}
const visualPass = visualMetrics.scenarios === 12 && Object.entries(visualMetrics).filter(([key]) => key !== 'scenarios').every(([, value]) => value === 0)
const failed = results.filter(item => item.status !== 0)
const summary = {
  engineeringGate: failed.length === 0 && visualPass ? 'PASS' : 'FAIL',
  automatedVisualGate: visualPass ? 'COMPLETE_CANDIDATE' : 'FAIL',
  results: results.map(item => ({ name: item.name, result: item.status === 0 ? 'PASS' : 'FAIL' })),
  visualMetrics,
}
await writeFile(path.join(outputRoot, 'ENTRY_GATE_SUMMARY.json'), `${JSON.stringify(summary, null, 2)}\n`, 'utf8')
await writeFile(path.join(outputRoot, 'ENTRY_GATE_SUMMARY.txt'), [
  `ENGINEERING_GATE = ${summary.engineeringGate}`,
  `AUTOMATED_VISUAL_GATE = ${summary.automatedVisualGate}`,
  ...summary.results.map(item => `${item.name} = ${item.result}`),
  `REAL_BROWSER_CONSOLE_ERRORS = ${visualMetrics.unexpectedConsoleErrors}`,
  `REAL_BROWSER_PAGE_ERRORS = ${visualMetrics.pageErrors}`,
  `HORIZONTAL_OVERFLOW_COUNT = ${visualMetrics.horizontalOverflow}`,
  `MISSING_LABEL_COUNT = ${visualMetrics.missingLabels}`,
  `SMALL_TOUCH_TARGET_COUNT = ${visualMetrics.smallTouchTargets}`,
  `RAW_AUTH_ERROR_COUNT = ${visualMetrics.rawAuthErrors}`,
].join('\n') + '\n', 'utf8')
console.log(JSON.stringify(summary, null, 2))
if (summary.engineeringGate !== 'PASS') process.exitCode = 1
