/** TEST ONLY: authenticated P4 review runtime; production components are mounted unchanged. */
import { createApp, nextTick, watch } from 'vue'
import App from '../../src/App.vue'
import router from '../../src/router'
import { pinia } from '../../src/stores'
import { useAuthStore } from '../../src/stores/auth'
import '../../src/design/tokens.css'
import '../../src/styles/global.css'

const params = new URLSearchParams(window.location.search)
const requestedRoute = params.get('route') || '/results'
const fixtureState = params.get('fixtureState') || ''
const nativeFetch = window.fetch.bind(window)

if (fixtureState === 'unauthorized' || fixtureState === 'degraded') {
  window.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url
    if (url.includes('/api/algorithms/tasks')) {
      const status = fixtureState === 'unauthorized' ? 403 : 503
      return new Response(JSON.stringify({ detail: fixtureState === 'unauthorized' ? 'access denied' : 'service unavailable' }), { status, headers: { 'content-type': 'application/json' } })
    }
    return nativeFetch(input, init)
  }
}

createApp(App).use(pinia).use(router).mount('#app')
await router.isReady()
await nextTick()
const authStore = useAuthStore()
if (authStore.authStatus !== 'authenticated') {
  await new Promise<void>(resolve => {
    const stop = watch(() => authStore.authStatus, status => {
      if (status === 'authenticated') { stop(); resolve() }
    }, { immediate: true })
  })
}
await router.replace(requestedRoute)
