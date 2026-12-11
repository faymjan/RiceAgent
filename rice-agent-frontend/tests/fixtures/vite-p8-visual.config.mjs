import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

// TEST ONLY: deterministic P8 final-sweep entry. It is excluded from production.
export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58281') },
  plugins: [{
    name: 'p8-final-sweep-visual-entry',
    transformIndexHtml: html => html.replace('/src/main.ts', '/tests/fixtures/final-ui-visual-fixture-harness.ts').replace('RiceAgent · 水稻栽培大模型智能体系统', 'P8 Final responsive and accessibility review'),
  }],
  server: { host: '127.0.0.1', port: 58282, strictPort: true },
})
