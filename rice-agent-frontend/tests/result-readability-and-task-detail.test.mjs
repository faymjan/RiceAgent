import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { transformWithEsbuild } from 'vite'

async function importTypeScript(entryPoint) {
  const source = await readFile(entryPoint, 'utf8')
  const result = await transformWithEsbuild(source, entryPoint, { loader: 'ts', format: 'esm' })
  return import(`data:text/javascript;base64,${Buffer.from(result.code).toString('base64')}`)
}

const readability = await importTypeScript('src/utils/resultReadability.ts')
const interaction = await importTypeScript('src/utils/taskDetailInteraction.ts')

const task = { task_id: 'task-real', status: 'success' }
const response = {
  task_id: 'task-real',
  status: 'success',
  result: { id: 'alg_result_real123', task_id: 'task-real' },
  result_files: [{ file_id: 'file-real', file_name: 'artifact.tif' }],
}

test('success task with an authorized real result is readable without result_ingested', () => {
  assert.equal(readability.taskCanQueryRegisteredResult(task, true), true)
  assert.equal(readability.isReadableAuthorizedResult(task.task_id, response), true)
})

test('success task without a registered result fails closed', () => {
  assert.equal(readability.taskCanQueryRegisteredResult(task, false), false)
  assert.equal(readability.isReadableAuthorizedResult(task.task_id, null), false)
})

test('403 result response fails closed because no authorized payload is accepted', () => {
  assert.equal(readability.isReadableAuthorizedResult(task.task_id, null), false)
})

test('404 result response fails closed because no real result resolves', () => {
  assert.equal(readability.isReadableAuthorizedResult(task.task_id, undefined), false)
})

test('real result artifacts are readable only with a matching real result payload', () => {
  assert.equal(readability.hasReadableResultArtifacts(task.task_id, response), true)
  assert.equal(readability.hasReadableResultArtifacts('another-task', response), false)
})

test('task selection switches the selected id and detail content source', () => {
  const first = interaction.taskSelectionFor({ task_id: 'task-one', label: 'one' })
  const second = interaction.taskSelectionFor({ task_id: 'task-two', label: 'two' })
  assert.deepEqual(first, { selectedTaskId: 'task-one', selectedTask: { task_id: 'task-one', label: 'one' } })
  assert.deepEqual(second, { selectedTaskId: 'task-two', selectedTask: { task_id: 'task-two', label: 'two' } })
})

test('view details brings the detail region into view and focuses it', async () => {
  const calls = []
  const target = {
    scrollIntoView(options) { calls.push(['scroll', options]) },
    focus(options) { calls.push(['focus', options]) },
  }
  assert.equal(await interaction.revealTaskDetail(target, async () => calls.push(['render'])), true)
  assert.deepEqual(calls, [
    ['render'],
    ['scroll', { behavior: 'smooth', block: 'start' }],
    ['focus', { preventScroll: true }],
  ])
})

test('production task list uses named route detail navigation and an accessible lifecycle region', async () => {
  const list = await readFile('src/presentation/pages/tasks/TasksPage.vue', 'utf8')
  const detail = await readFile('src/presentation/pages/tasks/TaskDetailPage.vue', 'utf8')
  assert.match(list, /ROUTE_NAMES\.taskDetail/)
  assert.match(list, /params: \{ taskId \}/)
  assert.match(detail, /aria-label="任务生命周期"/)
  assert.match(detail, /role="region"/)
})
