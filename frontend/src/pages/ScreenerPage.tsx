import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Card, Segmented, Slider, InputNumber, Table, Tag, Empty, Skeleton, Select, Space, Statistic, Row, Col } from 'antd'
import { FilterOutlined } from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import type { IndexListItem } from '../api/types'
import { fetchTop } from '../api/client'
import { fmtAnnualized, retColor } from '../utils/format'
import { ScoreText } from '../components/ScoreText'

type Horizon = 'ret_3y' | 'ret_5y' | 'ret_10y'

const HORIZON_LABEL: Record<Horizon, string> = {
  ret_3y: '近3年',
  ret_5y: '近5年',
  ret_10y: '近10年',
}

export default function ScreenerPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<IndexListItem[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [horizon, setHorizon] = useState<Horizon>('ret_3y')
  const [threshold, setThreshold] = useState<number>(8)
  const [market, setMarket] = useState<string>('all')

  useEffect(() => {
    let alive = true
    setLoading(true)
    fetchTop({ view: 'index', strategy: 'all', limit: 2000 })
      .then((d) => { if (alive) setData(d.indexes || []) })
      .catch(() => { if (alive) setData(null) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [])

  const markets = useMemo(
    () => Array.from(new Set((data || []).map((x) => x.market).filter(Boolean))) as string[],
    [data],
  )

  const filtered = useMemo(() => {
    if (!data) return []
    const x = threshold / 100
    return data
      .filter((r) => (market === 'all' ? true : r.market === market))
      .filter((r) => r[horizon] != null && (r[horizon] as number) >= x)
      .sort((a, b) => ((b[horizon] as number) ?? -9) - ((a[horizon] as number) ?? -9))
  }, [data, horizon, threshold, market])

  const columns: ColumnsType<IndexListItem> = [
    {
      title: '指数名称',
      dataIndex: 'index_name',
      width: 220,
      fixed: 'left',
      render: (_v, r) => (
        <div>
          <div style={{ fontWeight: 600 }}>{r.index_name}</div>
          <div style={{ marginTop: 2 }}>
            <Tag style={{ fontSize: 11, margin: 0 }}>{r.market}</Tag>
            <Tag color="geekblue" style={{ fontSize: 11, margin: '0 0 0 4px' }}>{r.index_type}</Tag>
          </div>
        </div>
      ),
    },
    ...(['ret_3y', 'ret_5y', 'ret_10y'] as Horizon[]).map((h): ColumnsType<IndexListItem>[number] => ({
      title: HORIZON_LABEL[h] + '年化',
      dataIndex: h,
      width: 110,
      align: 'center',
      sorter: (a, b) => ((a[h] as number) ?? -9) - ((b[h] as number) ?? -9),
      defaultSortOrder: h === horizon ? 'descend' : undefined,
      render: (v: number | null) => (
        <span style={{
          color: v == null ? '#cbd5e1' : retColor(v),
          fontWeight: h === horizon ? 700 : 500,
          background: h === horizon ? 'rgba(14,165,233,0.08)' : undefined,
          padding: '2px 8px',
          borderRadius: 6,
        }}>
          {v == null ? '—' : fmtAnnualized(v)}
        </span>
      ),
    })),
    {
      title: '综合评分',
      dataIndex: 'total_score',
      width: 100,
      align: 'center',
      sorter: (a, b) => (a.total_score ?? -1) - (b.total_score ?? -1),
      render: (v: number | null) => (v == null ? <span style={{ color: '#cbd5e1' }}>—</span> : <ScoreText value={v} size={16} />),
    },
  ]

  return (
    <div className="fade-in">
      <Card className="card" style={{ marginBottom: 16 }}>
        <Space size="large" wrap style={{ width: '100%', justifyContent: 'space-between' }}>
          <Space size="middle" wrap>
            <FilterOutlined style={{ fontSize: 18, color: '#0ea5e9' }} />
            <b>指数年化收益筛选</b>
            <Segmented
              value={horizon}
              onChange={(v) => setHorizon(v as Horizon)}
              options={[
                { label: '近3年年化', value: 'ret_3y' },
                { label: '近5年年化', value: 'ret_5y' },
                { label: '近10年年化', value: 'ret_10y' },
              ]}
            />
            <span style={{ color: '#475569' }}>
              年化收益率 ≥
              <InputNumber
                value={threshold}
                min={-20}
                max={40}
                step={1}
                onChange={(v) => setThreshold(v ?? 0)}
                addonAfter="%"
                style={{ width: 100, margin: '0 8px' }}
              />
            </span>
            <Select
              value={market}
              onChange={setMarket}
              style={{ width: 120 }}
              options={[
                { value: 'all', label: '全部市场' },
                ...markets.map((m) => ({ value: m, label: m })),
              ]}
            />
          </Space>
        </Space>
        <div style={{ marginTop: 16 }}>
          <Slider
            min={-10}
            max={30}
            step={0.5}
            value={threshold}
            onChange={setThreshold}
            tooltip={{ formatter: (v) => `${v}%` }}
          />
        </div>
        <Row gutter={24} style={{ marginTop: 4 }} align="middle">
          <Col><Statistic title="满足条件指数" value={filtered.length} suffix="只" valueStyle={{ color: '#0ea5e9', fontSize: 22 }} /></Col>
          <Col><Statistic title="筛选条件" value={`${HORIZON_LABEL[horizon]}年化 ≥ ${threshold}%`} valueStyle={{ fontSize: 16 }} /></Col>
          <Col flex="auto" style={{ textAlign: 'right', color: '#94a3b8', fontSize: 12 }}>
            成立不足年限的指数不参与筛选（显示"—"）；部分海外指数长周期年化以同源可投资 ETF 近似
          </Col>
        </Row>
      </Card>

      {loading ? (
        <Card><Skeleton active paragraph={{ rows: 8 }} /></Card>
      ) : !data ? (
        <Empty description="暂无评分数据，请先运行后端采集与评分" />
      ) : (
        <Card styles={{ body: { padding: 0 } }} className="card">
          <Table<IndexListItem>
            rowKey="index_code"
            columns={columns}
            dataSource={filtered}
            size="middle"
            scroll={{ x: 760 }}
            locale={{ emptyText: `没有指数满足「${HORIZON_LABEL[horizon]}年化 ≥ ${threshold}%」，可降低阈值试试` }}
            pagination={{
              defaultPageSize: 50,
              showSizeChanger: true,
              pageSizeOptions: [20, 50, 100],
              showTotal: (total) => `共 ${total} 只指数`,
            }}
            onRow={(r) => ({
              onClick: () => navigate(`/index/${r.index_code}`),
              style: { cursor: 'pointer' },
            })}
          />
        </Card>
      )}
    </div>
  )
}
