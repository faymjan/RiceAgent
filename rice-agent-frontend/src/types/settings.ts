export type ThemePreference = 'light' | 'dark' | 'system'
export type AuthState = 'authenticated' | 'logged_out'

export interface UserPreferences {
  userId: string
  themePreference: ThemePreference
}
