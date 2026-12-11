import type { ResultPresentation, ResultTechnicalItem } from './result'
import type { UserSemanticStatus } from './status'

export interface TaskLifecycleForUser {
  id: string
  label: string
  occurredAt: string
  status: UserSemanticStatus
}

export interface TaskPresentation {
  taskId: string
  title: string
  sourceLabel: string
  status: UserSemanticStatus
  statusLabel: string
  message: string
  fieldLabel: string
  seasonLabel: string
  createdAt: string
  updatedAt: string
  progress: number
  lifecycle: TaskLifecycleForUser[]
  result: ResultPresentation | null
  technicalItems: ResultTechnicalItem[]
}
