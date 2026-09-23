import { useEffect, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { InfoCircleOutlined, FilterOutlined } from '@ant-design/icons'
import { SearchBox } from './SearchBox'
import { fetchAbout } from '../api/client'

export function AppHeader() {
  const navigate = useNavigate()
  const location = useLocation()
  const [date, setDate] = useState<string | null>(null)

  useEffect(() => {
    fetchAbout()
      .then((a) => setDate(a.data_update.index_score_date))
      .catch(() => setDate(null))
  }, [location.pathname])

  return (
    <header className="app-header">
      <div className="app-header-inner">
        <div className="brand" onClick={() => navigate('/')}>
          <div className="brand-logo">📊</div>
          <div>
            <div className="brand-title">ETF 智能评分系统</div>
            <div className="brand-sub">综合评分 · 确定性系数 · 四象限策略</div>
          </div>
        </div>

        <div style={{ flex: 1, display: 'flex', justifyContent: 'center' }}>
          <SearchBox />
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 14, whiteSpace: 'nowrap' }}>
          <span className="hide-mobile" style={{ fontSize: 12, color: '#64748b' }}>
            数据更新：{date || '—'}
          </span>
          <span
            onClick={() => navigate('/screener')}
            title="指数年化收益筛选"
            style={{
              display: 'inline-flex', alignItems: 'center', gap: 4,
              fontSize: 13, cursor: 'pointer', padding: '4px 10px', borderRadius: 999,
              color: location.pathname === '/screener' ? '#fff' : '#0ea5e9',
              background: location.pathname === '/screener' ? '#0ea5e9' : 'rgba(14,165,233,0.1)',
            }}
          >
            <FilterOutlined /> 指数筛选
          </span>
          <InfoCircleOutlined
            style={{ fontSize: 18, color: '#0ea5e9', cursor: 'pointer' }}
            onClick={() => navigate('/about')}
          />
        </div>
      </div>
    </header>
  )
}
