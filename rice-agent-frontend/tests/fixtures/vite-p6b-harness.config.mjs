import { mergeConfig } from 'vite'
import base from '../../vite.config.ts'

export default mergeConfig(base, {
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('http://127.0.0.1:58197') },
  server: {
    host: '127.0.0.1',
    port: 58197,
    strictPort: true,
    proxy: { '/api/algorithms': { target: 'http://127.0.0.1:58201', changeOrigin: false } },
  },
})
