const TECHNICAL_ASSIGNMENT = /\b(?:provider_id|runtime_identity|tool_key|task_id|result_id|artifact_id)\s*[:=]\s*[^\s,;，；]+/gi
const WINDOWS_PATH = /\b[A-Za-z]:\\[^\s]+/g
const USER_PATH = /\/Users\/[^\s]+/g
const SECRET_ASSIGNMENT = /\b(?:password|session_secret|secret_hash)\s*[:=]\s*[^\s,;，；]+/gi

export function presentAssistantText(value: unknown): string {
  return String(value ?? '')
    .replace(WINDOWS_PATH, '本地路径已隐藏')
    .replace(USER_PATH, '本地路径已隐藏')
    .replace(SECRET_ASSIGNMENT, '敏感信息已隐藏')
    .replace(TECHNICAL_ASSIGNMENT, '技术标识已隐藏')
    .replace(/\balg_task_[A-Za-z0-9_-]+\b/g, '相关任务')
    .replace(/\balg_result_[A-Za-z0-9_-]+\b/g, '可信结果')
    .replace(/\bresult_ingested\b/gi, '结果已登记')
}

export function presentTechnicalText(value: unknown): string {
  return String(value ?? '')
    .replace(WINDOWS_PATH, '本地路径已隐藏')
    .replace(USER_PATH, '本地路径已隐藏')
    .replace(SECRET_ASSIGNMENT, '敏感信息已隐藏')
}
