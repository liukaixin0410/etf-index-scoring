import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发环境通过 proxy 转发到 FastAPI（默认 127.0.0.1:8765）
export default defineConfig({
  // 绝对路径：Cloudflare Pages 深链直达（/index/:code）时，相对 base 会把脚本
  // 解析到 /index/assets/...，再被 SPA 兜底改写成 HTML，导致 JS 加载失败白屏。
  base: '/',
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
