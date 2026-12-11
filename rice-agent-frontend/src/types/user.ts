export type UserRole = 'user' | 'base_manager' | 'farm_admin' | 'base_admin' | 'org_admin' | 'platform_manager' | 'platform_admin'
export type ConsoleType = 'user' | 'admin'
export type AllowedConsoleArea = 'none' | 'base_console' | 'platform_console'

export interface CurrentUser {
  id: string
  name: string
  role: UserRole
  consoleType: ConsoleType
  dataScopeLabel: string
}

export function roleLabel(role: UserRole) {
  return getAccountRoleLabel(role)
}

export function getAccountRoleLabel(roleOrProfile?: string) {
  switch (roleOrProfile) {
    case 'platform_manager':
    case 'platform_admin':
      return '平台负责人'
    case 'base_manager':
    case 'farm_admin':
    case 'base_admin':
    case 'org_admin':
      return '基地负责人'
    case 'unassigned_user':
      return '普通用户'
    case 'user':
    default:
      return '普通用户'
  }
}

export function getAllowedConsoleArea(roleOrProfile?: string): AllowedConsoleArea {
  switch (roleOrProfile) {
    case 'base_manager':
    case 'farm_admin':
    case 'base_admin':
    case 'org_admin':
      return 'base_console'
    case 'platform_manager':
    case 'platform_admin':
      return 'platform_console'
    default:
      return 'none'
  }
}

export function consoleAreaLabel(area: AllowedConsoleArea) {
  switch (area) {
    case 'base_console':
      return '生产管理后台'
    case 'platform_console':
      return '平台管理后台'
    default:
      return '无后台权限'
  }
}
