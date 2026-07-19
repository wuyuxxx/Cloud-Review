import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:9666',
        changeOrigin: true,
        ws: true
      }
    }
  },
  build: {
    outDir: '../app/web/dist'
  }
})
