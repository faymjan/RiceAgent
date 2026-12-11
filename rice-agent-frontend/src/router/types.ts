import 'vue-router'
import type { BackendAuthContext } from '@/api/auth'

export type UiCapability = keyof BackendAuthContext['ui_capabilities']
export type ProductArea = 'workbench' | 'production' | 'data' | 'analysis' | 'professional' | 'knowledge' | 'system' | 'auth'

declare module 'vue-router' {
  interface RouteMeta {
    requiresAuth?: boolean
    productArea?: ProductArea
    requiredCapability?: UiCapability
    contextPanel?: 'persistent' | 'drawer' | 'task-state-only'
  }
}
