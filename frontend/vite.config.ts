import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发环境通过 proxy 转发到 FastAPI（默认 127.0.0.1:8765）
export default defineConfig({
  // 默认根路径（Cloudflare/本地）；GitHub Pages 子路径部署时由 CI 注入
  // VITE_BASE=/etf-index-scoring/，保证脚本/样式/API 前缀正确。
  base: process.env.VITE_BASE || '/',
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
