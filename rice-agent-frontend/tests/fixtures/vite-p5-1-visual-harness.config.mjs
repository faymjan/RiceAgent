import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

// TEST ONLY: isolated P5.1 browser-review runtime.
export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58259') },
  plugins: [{ name: 'p5-1-visual-harness-entry', transformIndexHtml: html => html.replace('/src/main.ts', '/tests/fixtures/p5-visual-harness.ts').replace('RiceAgent · 水稻栽培大模型智能体系统', 'P5.1 Professional Tools review') }],
  server: { host: '127.0.0.1', port: 58258, strictPort: true },
})
