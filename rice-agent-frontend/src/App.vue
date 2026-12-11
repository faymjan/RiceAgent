<template>
  <SessionRestoringPage v-if="authStatus === 'restoring'" />
  <LoginPage
    v-else-if="authStatus !== 'authenticated'"
    :loading="loginPending"
    :error="loginError"
    :reason="loggedOutReason"
    @submit="handleLogin"
  />
  <RouteAccessBoundary v-else>
    <AppShell />
  </RouteAccessBoundary>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import AppShell from './presentation/layouts/AppShell.vue'
import LoginPage from './presentation/pages/auth/LoginPage.vue'
import RouteAccessBoundary from './presentation/pages/system/RouteAccessBoundary.vue'
import SessionRestoringPage from './presentation/pages/system/SessionRestoringPage.vue'
import { useRouteStateSync } from './presentation/composables/useRouteStateSync'
import { ROUTE_NAMES } from './router/routeNames'
import { sanitizeInternalRedirect } from './router/access'
import { useAuthStore } from './stores/auth'
import type { ThemePreference } from './types/settings'
import { loadThemePreference, resolveTheme } from './utils/userPreferences'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const {
  authStatus,
  loginPending,
  loginError,
  loggedOutReason,
} = storeToRefs(authStore)
const themePreference = ref<ThemePreference>(loadThemePreference())

let systemThemeMedia: MediaQueryList | null = null

function applyTheme() {
  const theme = resolveTheme(themePreference.value)
  document.documentElement.dataset.theme = theme
  document.documentElement.dataset.themePreference = themePreference.value
}

function handleAuthenticationRequired() {
  // Initial restore owns its own fail-closed transition. Treating that probe as
  // an expired active session would show a misleading warning on first visit.
  if (authStatus.value === 'restoring') return
  // A 401 returned by the login attempt describes invalid credentials, not an
  // authenticated session that needs clearing. Let the login store present it.
  if (route.name === ROUTE_NAMES.login && authStatus.value === 'logged_out') return
  authStore.handleAuthenticationRequired()
  void router.replace({ name: ROUTE_NAMES.login }).catch(() => undefined)
}

async function handleLogin(credentials: { identifier: string; password: string }) {
  await authStore.loginWithCredentials(credentials)
}

useRouteStateSync()

watch(
  [authStatus, () => route.fullPath],
  ([status]) => {
    if (status === 'restoring') return
    if (status === 'logged_out' && route.name !== ROUTE_NAMES.login) {
      const redirect = loggedOutReason.value === 'restore' ? sanitizeInternalRedirect(route.fullPath) : null
      void router.replace({ name: ROUTE_NAMES.login, query: redirect ? { redirect } : undefined })
      return
    }
    if (status === 'authenticated' && route.name === ROUTE_NAMES.login) {
      const redirect = sanitizeInternalRedirect(route.query.redirect)
      void router.replace(redirect || { name: ROUTE_NAMES.assistant })
    }
  },
  { immediate: true },
)

onMounted(async () => {
  applyTheme()
  systemThemeMedia = window.matchMedia?.('(prefers-color-scheme: dark)') ?? null
  systemThemeMedia?.addEventListener('change', applyTheme)
  window.addEventListener('rice-agent:authentication-required', handleAuthenticationRequired)
  // Preserve the router's already-declared intended-route contract on a cold
  // deep link; the initial URL must be resolved before restore can redirect.
  await router.isReady()
  void authStore.restore()
})

onUnmounted(() => {
  systemThemeMedia?.removeEventListener('change', applyTheme)
  window.removeEventListener('rice-agent:authentication-required', handleAuthenticationRequired)
})
</script>
