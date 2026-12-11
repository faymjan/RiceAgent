import type { BackendAuthContext } from '@/api/auth'
import type { SemanticOrganization, SemanticUser } from '@/domain/auth'
import type { CurrentUser } from '@/types/user'

export function mapAuthContextToUser(context: BackendAuthContext): CurrentUser {
  return {
    id: context.user_id,
    name: context.display_name || context.user_id,
    role: context.role as CurrentUser['role'],
    consoleType: context.is_platform_admin ? 'admin' : 'user',
    dataScopeLabel: context.scope_summary.org_scope,
  }
}

export function mapSemanticUser(context: BackendAuthContext): SemanticUser {
  return { id: context.user_id, displayName: context.display_name || context.user_id, role: context.role }
}

export function mapSemanticOrganization(context: BackendAuthContext): SemanticOrganization {
  return { id: context.org_id, scopeLabel: context.scope_summary.org_scope }
}
