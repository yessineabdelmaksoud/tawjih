import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
// En dev, /api est relayé vers tawjih-api (uvicorn, port 8000) : même origine, pas de CORS.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': process.env.TAWJIH_API ?? 'http://localhost:8000',
    },
  },
})
