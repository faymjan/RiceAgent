import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

// TEST ONLY: isolated V3 tool runtime; avoids inheriting a stale server process.
export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58259') },
  plugins: [{
    name: 'visual-reopen-tools-entry',
    transformIndexHtml: html => html.replace('/src/main.ts', '/tests/fixtures/p5-visual-harness.ts').replace('RiceAgent · 水稻栽培大模型智能体系统', 'Visual Reopen V3 tools'),
  }],
  server: { host: '127.0.0.1', port: 58258, strictPort: true },
})
