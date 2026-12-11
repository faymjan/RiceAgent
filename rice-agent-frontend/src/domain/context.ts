export interface ContextSelection {
  farmId: string
  fieldId: string
  seasonId: string
}

export interface RequestedContextIntent {
  kind: 'field-route'
  fieldId: string
}

export type ContextHydrationStatus = 'idle' | 'loading' | 'ready' | 'failed'
