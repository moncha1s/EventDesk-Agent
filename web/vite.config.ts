import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: {
    host: true, // reachable from a phone on the same Wi-Fi for QR check-in
    port: 5173,
    // Override with EVENTDESK_API_URL when port 8000 is taken.
    proxy: { '/api': process.env.EVENTDESK_API_URL ?? 'http://127.0.0.1:8000' },
  },
})
