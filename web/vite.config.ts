import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

const backend = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
  build: { assetsDir: 'static', chunkSizeWarningLimit: 2000 },
  server: {
    port: 5173,
    proxy: { '/api': backend, '/assets': backend, '/fonts': backend, '/icons': backend },
  },
})
