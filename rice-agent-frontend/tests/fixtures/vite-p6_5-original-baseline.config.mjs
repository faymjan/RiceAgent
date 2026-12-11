/** TEST ONLY runner for the read-only ORIGINAL_MAIN_FRONTEND comparison. */
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const root = resolve(here, '../../../../rice_agent_system/rice-agent-frontend')

export default defineConfig({
  root,
  plugins: [vue()],
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58212') },
  resolve: { alias: { '@': resolve(root, 'src') } },
  server: { host: '127.0.0.1', port: 58220, strictPort: true },
})
