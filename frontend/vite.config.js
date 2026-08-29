import process from 'node:process'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiBase = env.VITE_API_URL || 'http://localhost:8000'

  return {
    plugins: [react()],
    server: {
      // Proxy all /api and /webhooks requests to the FastAPI backend.
      // This eliminates CORS issues during local development.
      proxy: {
        '/api': { target: apiBase, changeOrigin: true },
        '/webhooks': { target: apiBase, changeOrigin: true },
        '/health': { target: apiBase, changeOrigin: true },
      },
    },
    define: {
      // Make the API base URL available to the React app without hardcoding.
      // Usage: const base = import.meta.env.VITE_API_URL ?? ''
      // The proxy makes direct /api calls work in dev without this.
      __API_URL__: JSON.stringify(apiBase),
    },
  }
})
