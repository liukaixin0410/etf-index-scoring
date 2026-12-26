import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { AppHeader } from './components/AppHeader'
import HomePage from './pages/HomePage'
import IndexDetailPage from './pages/IndexDetailPage'
import EtfDetailPage from './pages/EtfDetailPage'

export default function App() {
  return (
    <ConfigProvider locale={zhCN} theme={{ token: { colorPrimary: '#0ea5e9', borderRadius: 10 } }}>
      <HashRouter>
        <div className="app-shell">
          <AppHeader />
          <main className="app-main">
            <Routes>
              {/* 一级页面：首页（榜单 + 筛选 + 规则说明全部整合于此） */}
              <Route path="/" element={<HomePage />} />
              {/* 二级页面：指数 / 基金详情 */}
              <Route path="/index/:code" element={<IndexDetailPage />} />
              <Route path="/etf/:code" element={<EtfDetailPage />} />
              {/* 旧的筛选页 / 关于页链接自动回首页，避免收藏夹 404 */}
              <Route path="/screener" element={<Navigate to="/" replace />} />
              <Route path="/about" element={<Navigate to="/" replace />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
          <footer className="app-footer">
            <div className="app-footer-inner">
              ETF 指数评分系统 · 数据来源：腾讯/新浪行情（公开渠道），仅供研究参考，不构成投资建议。
              <br />
              评分模型版本 v1.0 · 市场有风险，投资需谨慎。
            </div>
          </footer>
        </div>
      </HashRouter>
    </ConfigProvider>
  )
}
