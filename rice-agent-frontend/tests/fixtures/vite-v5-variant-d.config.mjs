import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

// TEST ONLY: deterministic V5 Variant D RGB review runtime.
export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58291') },
  plugins: [{
    name: 'v5-variant-d-entry',
    transformIndexHtml: html => html
      .replace('/src/main.ts', '/tests/fixtures/p5-visual-harness.ts')
      .replace('RiceAgent · 水稻栽培大模型智能体系统', 'V5 Variant D Flagship Review'),
  }],
  server: { host: '127.0.0.1', port: 58272, strictPort: true },
})
