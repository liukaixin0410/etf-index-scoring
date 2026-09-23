import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发环境通过 proxy 转发到 FastAPI（默认 127.0.0.1:8765）
export default defineConfig({
  // 相对路径，便于部署到 GitHub Pages 等子路径（配合 HashRouter）
  base: './',
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    proxy: {
      '/api': {
        target: process.env.VITE_API_TARGET || 'http://127.0.0.1:8765',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks: {
          react: ['react', 'react-dom', 'react-router-dom'],
          antd: ['antd', '@ant-design/icons'],
          echarts: ['echarts', 'echarts-for-react'],
        },
      },
    },
  },
})
