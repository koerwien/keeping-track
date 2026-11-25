import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// dev: vite serves the SPA and proxies /api (incl. websockets) to FastAPI
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        ws: true,
      },
    },
  },
})
