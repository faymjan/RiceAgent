import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

// TEST ONLY: P7 uses the accepted authenticated fixture to exercise real Vue
// routes, browser history and visible handoff controls.
export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58271') },
  plugins: [{
    name: 'p7-handoff-visual-entry',
    transformIndexHtml: html => html.replace('/src/main.ts', '/tests/fixtures/final-ui-visual-fixture-harness.ts').replace('RiceAgent · 水稻栽培大模型智能体系统', 'P7 Cross-module handoff review'),
  }],
  server: { host: '127.0.0.1', port: 58272, strictPort: true },
})
