/** TEST ONLY. Renders the real login boundary without bypassing production auth. */
import { createApp } from 'vue'
import LoginPage from '../../src/presentation/pages/auth/LoginPage.vue'
import '../../src/design/tokens.css'
import '../../src/styles/global.css'

createApp(LoginPage, { pending: false, error: '' }).mount('#app')
