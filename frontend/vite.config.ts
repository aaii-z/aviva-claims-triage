import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server forwards API and WebSocket calls to the backend, so no CORS is needed.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/ws': { target: 'ws://localhost:8000', ws: true },
    },
  },
})
