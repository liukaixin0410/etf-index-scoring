import { useEffect, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { InfoCircleOutlined, FilterOutlined, SyncOutlined } from '@ant-design/icons'
import { message } from 'antd'
import { SearchBox } from './SearchBox'
import { fetchAbout, triggerDataUpdate } from '../api/client'

export function AppHeader() {
  const navigate = useNavigate()
  const location = useLocation()
  const [date, setDate] = useState<string | null>(null)
  const [updating, setUpdating] = useState(false)

  // GitHub Pages 是纯静态托管，无法安全存放 GitHub Token 来触发工作流，
  // 因此在 *.github.io 域名下隐藏手动触发按钮（每日 17:00 定时任务仍会自动更新）。
  const isGithubPages = /(^|\.)github\.io$/.test(window.location.hostname)

  async function handleUpdate() {
    if (updating) return
    setUpdating(true)
    try {
      const r = await triggerDataUpdate()
      if (r.triggered) {
        message.success('已开始更新数据，约 10–15 分钟后刷新页面查看')
      } else if (r.alreadyRunning) {
        message.info('数据正在更新中，请稍后再刷新查看')
      } else {
        message.error('触发失败，请稍后重试')
      }
    } catch {
      message.error('触发失败，请稍后重试')
    } finally {
      setUpdating(false)
    }
  }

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
          {!isGithubPages && (
            <span
              onClick={handleUpdate}
              title="手动触发数据更新（约 10–15 分钟）"
              style={{
                display: 'inline-flex', alignItems: 'center', gap: 4,
                fontSize: 13, cursor: updating ? 'default' : 'pointer',
                padding: '4px 10px', borderRadius: 999,
                color: '#059669', background: 'rgba(5,150,105,0.1)',
                opacity: updating ? 0.7 : 1,
              }}
            >
              <SyncOutlined spin={updating} /> 更新数据
            </span>
          )}
          <InfoCircleOutlined
            style={{ fontSize: 18, color: '#0ea5e9', cursor: 'pointer' }}
            onClick={() => navigate('/about')}
          />
        </div>
      </div>
    </header>
  )
}
