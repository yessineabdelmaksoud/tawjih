import { readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const httpsActif = process.env.TAWJIH_HTTPS === '1'

// https://vite.dev/config/
// En dev, /api est relayé vers tawjih-api (uvicorn, port 8000) : même origine, pas de CORS.
export default defineConfig({
  plugins: [react()],
  cacheDir: httpsActif ? 'node_modules/.vite-https' : 'node_modules/.vite',
  server: {
    host: '0.0.0.0',
    port: httpsActif ? 5443 : 5173,
    https: httpsActif ? {
      key: readFileSync(new URL('../.local/https/server.key', import.meta.url)),
      cert: readFileSync(new URL('../.local/https/server.crt', import.meta.url)),
    } : undefined,
    strictPort: true,
    proxy: {
      '/api': process.env.TAWJIH_API ?? 'http://127.0.0.1:8000',
    },
  },
})
