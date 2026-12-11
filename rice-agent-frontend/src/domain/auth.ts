export type FrontendAuthStatus = 'restoring' | 'authenticated' | 'logged_out'

export interface SemanticUser {
  id: string
  displayName: string
  role: string
}

export interface SemanticOrganization {
  id: string
  scopeLabel: string
}

export interface UserOrganizationScope {
  userId: string
  orgId: string
}
