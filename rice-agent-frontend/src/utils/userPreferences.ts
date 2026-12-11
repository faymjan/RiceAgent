import type { ThemePreference } from '@/types/settings'

export const THEME_STORAGE_KEY = 'rice_agent_theme_preference_v1'

const DEFAULT_THEME: ThemePreference = 'system'

export function loadThemePreference(): ThemePreference {
  const value = localStorage.getItem(THEME_STORAGE_KEY)
  return value === 'light' || value === 'dark' || value === 'system' ? value : DEFAULT_THEME
}

export function saveThemePreference(preference: ThemePreference) {
  localStorage.setItem(THEME_STORAGE_KEY, preference)
}

export function resolveTheme(preference: ThemePreference): 'light' | 'dark' {
  if (preference === 'system') {
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  }
  return preference
}
