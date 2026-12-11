import { createRouter, createWebHistory } from 'vue-router'
import { isSafeEntityId } from './access'
import { ROUTE_NAMES } from './routeNames'
import { routes } from './routes'
import './types'

const SAFE_PARAM_NAMES = ['conversationId', 'fieldId', 'resultId', 'taskId'] as const

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  const invalid = SAFE_PARAM_NAMES.some((name) => name in to.params && !isSafeEntityId(to.params[name]))
  return invalid ? { name: ROUTE_NAMES.notFound, replace: true } : true
})

export default router
