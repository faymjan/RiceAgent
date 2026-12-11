import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

// TEST ONLY: production Vue components run against the existing authenticated
// visual backend rather than a parallel product API surface.
export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58256') },
  plugins: [{
    name: 'p5-visual-harness-entry',
    transformIndexHtml: html => html.replace('/src/main.ts', '/tests/fixtures/p5-visual-harness.ts').replace('RiceAgent · 水稻栽培大模型智能体系统', 'P5 Professional Tools review'),
  }],
  server: { host: '127.0.0.1', port: 58257, strictPort: true },
})
