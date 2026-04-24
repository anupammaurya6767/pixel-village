import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const target = 'http://localhost:8080'
const proxyOpts = { target, changeOrigin: true }

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/agents':      proxyOpts,
      '/spawn-tree':  proxyOpts,
      '/health':      proxyOpts,
      '/apps':        proxyOpts,
      '/ideas':       proxyOpts,
      '/healing':     proxyOpts,
      '/evolution':   proxyOpts,
      '/deploy':      proxyOpts,
      '/.well-known': proxyOpts,
      '/a2a':         proxyOpts,
    }
  }
})
