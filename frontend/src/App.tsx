import { HashRouter, Routes, Route } from 'react-router-dom'
import { AppHeader } from './components/AppHeader'
import { RiskFooter } from './components/RiskFooter'
import HomePage from './pages/HomePage'
import IndexDetailPage from './pages/IndexDetailPage'
import EtfDetailPage from './pages/EtfDetailPage'
import ScreenerPage from './pages/ScreenerPage'
import AboutPage from './pages/AboutPage'

export default function App() {
  return (
    <HashRouter>
      <div className="app-shell">
        <AppHeader />
        <main className="app-main">
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/index/:code" element={<IndexDetailPage />} />
            <Route path="/etf/:code" element={<EtfDetailPage />} />
            <Route path="/screener" element={<ScreenerPage />} />
            <Route path="/about" element={<AboutPage />} />
          </Routes>
        </main>
        <RiskFooter />
      </div>
    </HashRouter>
  )
}
