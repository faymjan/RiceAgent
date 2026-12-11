import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { pinia } from './stores'
import './design/tokens.css'
import './styles/global.css'

createApp(App).use(pinia).use(router).mount('#app')
