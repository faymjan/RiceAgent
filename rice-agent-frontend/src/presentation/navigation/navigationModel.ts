import type { ProductArea } from '@/router/types'
import type { RouteName } from '@/router/routeNames'
import { ROUTE_NAMES } from '@/router/routeNames'

export type PrimaryNavigationKey = 'assistant' | 'farms' | 'outcomes' | 'tools'

export type PrimaryNavigationItem = Readonly<{
  key: PrimaryNavigationKey
  label: string
  routeName: RouteName | null
  implemented: boolean
}>

export const PRIMARY_NAVIGATION: readonly PrimaryNavigationItem[] = [
  { key: 'assistant', label: '智能助手', routeName: ROUTE_NAMES.assistant, implemented: true },
  { key: 'farms', label: '我的农田', routeName: ROUTE_NAMES.farms, implemented: true },
  { key: 'outcomes', label: '任务与成果', routeName: ROUTE_NAMES.results, implemented: true },
  { key: 'tools', label: '专业工具', routeName: ROUTE_NAMES.expert, implemented: true },
]

export function isImplementedPrimaryNavigation(
  item: PrimaryNavigationItem,
): item is PrimaryNavigationItem & { routeName: RouteName; implemented: true } {
  return item.implemented && item.routeName !== null
}

export const VISIBLE_PRIMARY_NAVIGATION = PRIMARY_NAVIGATION.filter(isImplementedPrimaryNavigation)

export function activeNavigationForProductArea(area: ProductArea | undefined): PrimaryNavigationKey | null {
  if (area === 'workbench') return 'assistant'
  if (area === 'production' || area === 'data') return 'farms'
  if (area === 'analysis') return 'outcomes'
  if (area === 'professional') return 'tools'
  return null
}
