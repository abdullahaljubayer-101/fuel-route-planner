/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the Django API runs on port 8000; on Vercel both sit behind one domain.
// API_ORIGIN points the dev and preview servers at another API, for example the live one.
const api = process.env.API_ORIGIN ?? 'http://127.0.0.1:8000'
const proxy = { '/api': { target: api, changeOrigin: true } }

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
  build: {
    sourcemap: true,
    // The map chunk (MapLibre, about 270 kB gzipped) loads after the first paint.
    chunkSizeWarningLimit: 1100,
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    coverage: { provider: 'v8', include: ['src/**'], exclude: ['src/test/**', 'src/main.tsx'] },
  },
})
