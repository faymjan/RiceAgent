export interface TaskSelection<T> {
  selectedTaskId: string
  selectedTask: T
}

interface DetailRegionTarget {
  scrollIntoView(options?: ScrollIntoViewOptions): void
  focus(options?: FocusOptions): void
}

export function taskSelectionFor<T extends { task_id: string }>(task: T): TaskSelection<T> {
  return {
    selectedTaskId: task.task_id,
    selectedTask: task,
  }
}

export async function revealTaskDetail(
  target: DetailRegionTarget | null,
  afterRender: () => Promise<unknown>,
): Promise<boolean> {
  await afterRender()
  if (!target) return false
  target.scrollIntoView({ behavior: 'smooth', block: 'start' })
  target.focus({ preventScroll: true })
  return true
}
