import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { getBackendAuthContext, login, logout, type BackendAuthContext } from '@/api/auth'
import { ApiRequestError } from '@/api/client'
import { mapAuthContextToUser, mapSemanticOrganization, mapSemanticUser } from '@/adapters/auth'
import type { FrontendAuthStatus } from '@/domain/auth'
import type { CurrentUser } from '@/types/user'
import { useContextStore } from './context'
import { useConversationStore } from './conversation'
import { useWorkspaceStore } from './workspace'

export type LoggedOutReason = 'restore' | 'explicit' | 'expired'

export interface AuthStoreServices {
  getContext: typeof getBackendAuthContext
  login: typeof login
  logout: typeof logout
}

const defaultServices: AuthStoreServices = { getContext: getBackendAuthContext, login, logout }

export const useAuthStore = defineStore('auth', () => {
  const authStatus = ref<FrontendAuthStatus>('restoring')
  const currentUser = ref<CurrentUser | null>(null)
  const authContext = ref<BackendAuthContext | null>(null)
  const loginPending = ref(false)
  const loginError = ref('')
  const loggedOutReason = ref<LoggedOutReason>('restore')
  const requestEpoch = ref(0)
  const contextFetchCount = ref(0)
  let controller: AbortController | null = null

  const currentOrg = computed(() => authContext.value ? mapSemanticOrganization(authContext.value) : null)
  const semanticUser = computed(() => authContext.value ? mapSemanticUser(authContext.value) : null)
  const capabilities = computed(() => authContext.value?.ui_capabilities ?? null)

  function beginRequest() {
    requestEpoch.value += 1
    controller?.abort()
    controller = new AbortController()
    return { epoch: requestEpoch.value, signal: controller.signal }
  }

  function setDependentScopes(context: BackendAuthContext) {
    const scope = { userId: context.user_id, orgId: context.org_id }
    useContextStore().setOwnerScope(scope)
    useConversationStore().setScope(scope)
    useWorkspaceStore().setOwnerScope(scope)
  }

  function clearDependentScopes() {
    useWorkspaceStore().clearScopedState()
    useContextStore().clearScopedState()
    useConversationStore().clearScope()
  }

  function applyAuthenticatedContext(context: BackendAuthContext) {
    authContext.value = context
    currentUser.value = mapAuthContextToUser(context)
    setDependentScopes(context)
    authStatus.value = 'authenticated'
  }

  function clearProjection(reason: LoggedOutReason) {
    authContext.value = null
    currentUser.value = null
    loginPending.value = false
    loginError.value = ''
    loggedOutReason.value = reason
    authStatus.value = 'logged_out'
    clearDependentScopes()
  }

  async function restore(services: AuthStoreServices = defaultServices): Promise<boolean> {
    const request = beginRequest()
    authStatus.value = 'restoring'
    loginError.value = ''
    contextFetchCount.value += 1
    try {
      const context = await services.getContext(request.signal)
      if (request.epoch !== requestEpoch.value) return false
      applyAuthenticatedContext(context)
      return true
    } catch {
      if (request.epoch !== requestEpoch.value) return false
      clearProjection('restore')
      return false
    }
  }

  async function loginWithCredentials(
    credentials: { identifier: string; password: string },
    services: AuthStoreServices = defaultServices,
  ): Promise<boolean> {
    const request = beginRequest()
    loginPending.value = true
    loginError.value = ''
    try {
      await services.login(credentials.identifier, credentials.password)
      if (request.epoch !== requestEpoch.value) return false
      contextFetchCount.value += 1
      const context = await services.getContext(request.signal)
      if (request.epoch !== requestEpoch.value) return false
      applyAuthenticatedContext(context)
      return true
    } catch (cause) {
      if (request.epoch !== requestEpoch.value) return false
      loginError.value = cause instanceof ApiRequestError && cause.status === 401 ? '账号或密码错误。' : '暂时无法登录，请稍后重试。'
      return false
    } finally {
      if (request.epoch === requestEpoch.value) loginPending.value = false
    }
  }

  async function logoutCurrentSession(services: AuthStoreServices = defaultServices) {
    beginRequest()
    clearProjection('explicit')
    await services.logout().catch(() => undefined)
  }

  function handleAuthenticationRequired() {
    beginRequest()
    clearProjection('expired')
  }

  return {
    authStatus, currentUser, authContext, currentOrg, semanticUser, capabilities,
    loginPending, loginError, loggedOutReason, requestEpoch, contextFetchCount,
    restore, loginWithCredentials, logoutCurrentSession, handleAuthenticationRequired,
  }
})
