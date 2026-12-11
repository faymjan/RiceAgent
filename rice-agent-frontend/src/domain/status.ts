export type UserSemanticStatus = 'ready' | 'working' | 'complete' | 'needs_attention' | 'unavailable' | 'failed'

export interface TechnicalDetail {
  rawCode?: string
  rawStatus?: string
  rawReason?: string
  detail?: Record<string, unknown>
}
