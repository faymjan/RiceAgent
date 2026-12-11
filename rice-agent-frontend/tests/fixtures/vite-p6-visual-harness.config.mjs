import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58261') },
  plugins: [{
    name: 'p6-visual-harness-entry',
    transformIndexHtml: html => html.replace('/src/main.ts', '/tests/fixtures/final-ui-visual-fixture-harness.ts').replace('RiceAgent · 水稻栽培大模型智能体系统', 'P6 Knowledge / Admin review'),
  }],
  server: { host: '127.0.0.1', port: 58262, strictPort: true },
})
