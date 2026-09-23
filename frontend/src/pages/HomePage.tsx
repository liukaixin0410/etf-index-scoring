import { useEffect, useMemo, useState } from 'react'
import { Segmented, Tabs, Alert, Card, Skeleton, Empty } from 'antd'
import {
  BarChartOutlined, FundOutlined, SwapOutlined,
} from '@ant-design/icons'
import type { TopResponse } from '../api/types'
import { fetchTop } from '../api/client'
import { IndexTable } from '../components/IndexTable'
import { EtfTable } from '../components/EtfTable'
import { quadrantColor } from '../theme/tokens'

type View = 'index' | 'etf' | 'compare'

const STRATEGY_TABS = [
  { key: 'all', label: '全部' },
  { key: 'broad', label: '宽基' },
  { key: 'growth', label: '成长' },
  { key: 'cycle', label: '周期' },
  { key: 'overseas_value', label: '海外价值' },
  { key: 'overseas_growth', label: '海外成长' },
]
const STRATEGY_TYPE: Record<string, string> = {
  broad: '宽基价值型',
  growth: '成长科技型',
  cycle: '周期行业型',
  overseas_value: '海外价值型',
  overseas_growth: '海外成长型',
}

export default function HomePage() {
  const [view, setView] = useState<View>('index')
  const [strategy, setStrategy] = useState('all')
  const [data, setData] = useState<TopResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    setLoading(true)
    // compare 视图一次返回指数+ETF，前端据此派生三视图，切换无需刷新
    fetchTop({ view: 'compare', strategy: 'all', limit: 2000 })
      .then((d) => { if (alive) setData(d) })
      .catch(() => { if (alive) setData(null) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [])

  const itype = STRATEGY_TYPE[strategy]
  const indexes = useMemo(
    () => (data?.indexes || []).filter((x) => !itype || x.index_type === itype),
    [data, itype],
  )
  const etfs = useMemo(
    () => (data?.etfs || []).filter((x) => !itype || x.index_type === itype),
    [data, itype],
  )

  return (
    <div className="fade-in">
      <Banner data={data} loading={loading} />

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, justifyContent: 'space-between', marginBottom: 16 }}>
        <Segmented
          value={view}
          onChange={(v) => setView(v as View)}
          options={[
            { label: '指数视角', value: 'index', icon: <BarChartOutlined /> },
            { label: '基金视角', value: 'etf', icon: <FundOutlined /> },
            { label: '综合对标', value: 'compare', icon: <SwapOutlined /> },
          ]}
        />
        <Tabs
          activeKey={strategy}
          onChange={setStrategy}
          items={STRATEGY_TABS.map((t) => ({ key: t.key, label: t.label }))}
          style={{ marginBottom: 0 }}
        />
      </div>

      {loading ? (
        <Card><Skeleton active paragraph={{ rows: 8 }} /></Card>
      ) : !data ? (
        <Empty description="暂无评分数据，请先运行后端评分引擎" />
      ) : view === 'compare' ? (
        <CompareView data={data} indexes={indexes} etfs={etfs} />
      ) : view === 'index' ? (
        <Card styles={{ body: { padding: 0 } }} className="card">
          <IndexTable data={indexes} loading={loading} />
        </Card>
      ) : (
        <Card styles={{ body: { padding: 0 } }} className="card">
          <EtfTable data={etfs} loading={loading} />
        </Card>
      )}
    </div>
  )
}

function Banner({ data, loading }: { data: TopResponse | null; loading: boolean }) {
  if (loading || !data?.banner) {
    return (
      <div className="banner" style={{ background: 'linear-gradient(135deg,#475569,#334155)' }}>
        <Skeleton active paragraph={{ rows: 1 }} title={{ width: 180 }} />
      </div>
    )
  }
  const b = data.banner
  const color = quadrantColor(b.strategy_quadrant, b.quadrant_color)
  return (
    <div className="banner fade-in" style={{ background: `linear-gradient(135deg, ${color}, #0ea5e9)` }}>
      <div className="banner-label">今日最强信号 · {data.meta.score_date}</div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 24, flexWrap: 'wrap' }}>
        <div>
          <div className="banner-name">{b.index_name}</div>
          <div className="banner-score">{b.total_score?.toFixed(1)}</div>
        </div>
        <div style={{ zIndex: 1 }}>
          <div className="banner-quad">{b.strategy_quadrant}</div>
          <div style={{ marginTop: 8, fontSize: 13, opacity: 0.92 }}>
            建议仓位 {b.position_advice} · {b.grade_label}
          </div>
        </div>
      </div>
    </div>
  )
}

function CompareView({ data, indexes, etfs }: { data: TopResponse; indexes: any[]; etfs: any[] }) {
  return (
    <div>
      {data.mismatches.length > 0 && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16, borderRadius: 12 }}
          message={`发现 ${data.mismatches.length} 个「指数好但基金差」错配`}
          description={
            <div>
              {data.mismatches.map((m) => (
                <div key={m.index_code} style={{ fontSize: 13, marginTop: 4 }}>
                  <b>{m.index_name}</b>（指数 {m.index_total?.toFixed(0)} 分）→ 最佳基金
                  <b> {m.best_etf_name}</b> {m.badge.emoji} {m.premium_status}
                </div>
              ))}
            </div>
          }
        />
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: 16 }}>
        <Card title="指数视角（按综合分）" size="small" styles={{ body: { padding: 0 } }} className="card">
          <IndexTable data={indexes} loading={false} />
        </Card>
        <Card title="基金视角（按 ETF 综合分）" size="small" styles={{ body: { padding: 0 } }} className="card">
          <EtfTable data={etfs} loading={false} />
        </Card>
      </div>
    </div>
  )
}
