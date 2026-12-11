import { API_BASE_URL, get, post } from './client'

export interface BackendAuthContext {
  user_id: string
  display_name: string
  org_id: string
  role: string
  is_platform_admin: boolean
  is_org_admin: boolean
  source: string
  scope_summary: {
    org_scope: string
    farm_scope: 'all_in_org' | 'assigned_only' | 'none' | string
    field_scope: 'all_in_org' | 'assigned_only' | 'none' | string
    algorithm_task_scope: 'org_admin_all' | 'assigned_or_created' | 'created_only' | string
    result_file_scope: 'inherits_task' | string
    chat_context_scope: 'all_in_org' | 'assigned_context' | 'general_only' | string
    menu_profile: 'platform_admin' | 'org_admin' | 'farm_admin' | 'user' | 'unassigned_user' | string
    assignment_state: 'all_in_org' | 'assigned_farm' | 'assigned_field' | 'none' | string
    assigned_farm_count: number
    assigned_field_count: number
  }
  ui_capabilities: {
    can_use_general_chat: boolean
    can_use_farm_chat: boolean
    can_use_field_chat: boolean
    can_view_farm_overview: boolean
    can_manage_farm_profile: boolean
    can_request_new_farm: boolean
    can_create_farm: boolean
    can_view_user_console: boolean
    can_view_fields: boolean
    can_manage_fields: boolean
    can_view_soil: boolean
    can_upload_soil: boolean
    can_view_imagery: boolean
    can_upload_imagery: boolean
    can_view_cultivation_records: boolean
    can_manage_cultivation_records: boolean
    can_view_fertilizer_records: boolean
    can_manage_fertilizer_records: boolean
    can_view_algorithm_tasks: boolean
    can_create_algorithm_tasks: boolean
    can_view_algorithm_results: boolean
    can_use_agent_chat: boolean
    can_view_cross_org: boolean
    can_download_result_files: boolean
    can_manage_users: boolean
    can_assign_farms: boolean
    can_assign_fields: boolean
    can_request_permission: boolean
    can_view_source_governance: boolean
    can_view_data_governance: boolean
    can_view_system_settings: boolean
  }
  warnings: string[]
}

export function getBackendAuthContext(signal?: AbortSignal): Promise<BackendAuthContext> {
  return get<BackendAuthContext>('/api/auth/context', signal)
}

export interface LoginResponse {
  authenticated: true
  user_id: string
  display_name: string
  org_id: string
  role: string
}

export function login(identifier: string, password: string): Promise<LoginResponse> {
  return post<{ identifier: string; password: string }, LoginResponse>('/api/auth/login', { identifier, password })
}

export async function logout(): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/auth/logout`, { method: 'POST', credentials: 'include' })
  if (!response.ok) throw new Error('退出登录失败')
}
