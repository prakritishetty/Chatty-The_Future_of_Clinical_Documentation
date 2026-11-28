import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The API is served from the same origin (proxied in dev), so the session cookie and CSRF header just work.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: 'http://127.0.0.1:8888', changeOrigin: false },
    },
  },
  build: {
    chunkSizeWarningLimit: 900,
  },
})
