import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Build into ../public: app.py serves it locally, Vercel serves it as static files.
export default defineConfig({
  plugins: [react()],
  build: { outDir: '../public', emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },   // npm run dev + python app.py
})
