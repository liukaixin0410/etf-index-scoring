import { Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useNavigate } from 'react-router-dom'
import type { EtfListItem } from '../api/types'
import { ScoreText } from './ScoreText'
import { QuadrantTag } from './QuadrantTag'
import { scoreColor } from '../theme/tokens'
import { fmtPremiumPct, fmtSpreadBp, fmtTurnover, confidenceMark, fmtAnnualized, retColor } from '../utils/format'

export function EtfTable({ data, loading }: { data: EtfListItem[]; loading: boolean }) {
  const navigate = useNavigate()

  const columns: ColumnsType<EtfListItem> = [
    {
      title: 'ETF 名称',
      dataIndex: 'etf_name',
      width: 210,
      fixed: 'left',
      render: (_v, r) => (
        <div>
          <div style={{ fontWeight: 600 }}>{r.etf_name}</div>
          <div style={{ marginTop: 2 }}>
            <Tag style={{ fontSize: 11, margin: 0 }}>{r.market}</Tag>
            <span style={{ fontSize: 11, color: '#94a3b8', marginLeft: 6 }}>{r.etf_code}</span>
          </div>
        </div>
      ),
    },
    {
      title: 'ETF综合分',
      dataIndex: 'etf_total_score',
      width: 100,
      align: 'center',
      sorter: (a, b) => (a.etf_total_score ?? -1) - (b.etf_total_score ?? -1),
      defaultSortOrder: 'descend',
      render: (v: number) => <ScoreText value={v} size={18} />,
    },
    {
      title: '基金质量分',
      dataIndex: 'fund_quality_score',
      width: 100,
      align: 'center',
      sorter: (a, b) => (a.fund_quality_score ?? -1) - (b.fund_quality_score ?? -1),
      render: (v: number) => <ScoreText value={v} size={15} />,
    },
    {
      title: '跟踪指数',
      dataIndex: 'index_name',
      width: 130,
      className: 'hide-mobile',
      render: (_v, r) =>
        r.index_code ? (
          <a onClick={(e) => { e.stopPropagation(); navigate(`/index/${r.index_code}`) }}>
            {r.index_name || r.index_code}
          </a>
        ) : '—',
    },
    {
      title: '溢价率',
      dataIndex: 'premium_pct',
      width: 90,
      align: 'center',
      sorter: (a, b) => (a.premium_pct ?? -999) - (b.premium_pct ?? -999),
      render: (v: number) => (
        <span className="num-nowrap" style={{ fontWeight: 700, color: premiumColor(v) }}>{fmtPremiumPct(v)}</span>
      ),
    },
    {
      title: '溢价状态',
      dataIndex: 'premium_status',
      width: 120,
      render: (_v, r) => (
        <Tooltip title={`${r.premium_badge.text}`}>
          <Tag color={r.premium_badge.tone === 'success' ? 'success' : r.premium_badge.tone}
               style={{ margin: 0, borderRadius: 999 }}>
            {r.premium_badge.emoji} {r.premium_badge.text}
          </Tag>
        </Tooltip>
      ),
    },
    {
      title: '买卖价差',
      dataIndex: 'spread_bp',
      width: 90,
      align: 'center',
      className: 'hide-mobile',
      sorter: (a, b) => (a.spread_bp ?? 9999) - (b.spread_bp ?? 9999),
      render: (v: number, r) => (
        <span style={{ color: r.spread_status === '警告' ? '#fb923c' : '#475569' }}>
          {fmtSpreadBp(v)}
        </span>
      ),
    },
    {
      title: '成交额',
      dataIndex: 'turnover',
      width: 90,
      align: 'center',
      className: 'hide-mobile',
      sorter: (a, b) => (a.turnover ?? -1) - (b.turnover ?? -1),
      render: (v: number) => <span style={{ color: '#475569' }}>{fmtTurnover(v)}</span>,
    },
    ...([...Array(20)].map((_, i) => i + 1).map((n) => {
      const yr = `${n}y` as const
      return {
        title: (
          <Tooltip title={`近 ${n} 年：从 ${n} 年前那一年 1 月第一个交易日收盘到最新交易日（含今年），按 ${n} 年复利开方年化；成立晚于起点年时自实际首个交易日起算。基金2年以上取跟踪指数口径。`}>
            <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>近{n}年年化</span>
          </Tooltip>
        ),
        dataIndex: `ret_${yr}` as const,
        key: `ret_${yr}`,
        width: 92,
        align: 'center' as const,
        className: 'hide-mobile',
        sorter: (a: EtfListItem, b: EtfListItem) =>
          (((a as unknown as Record<string, number | null>)[`ret_${yr}`]) ?? -99) -
          (((b as unknown as Record<string, number | null>)[`ret_${yr}`]) ?? -99),
        render: (v: number | null) => (
          <span className="num-nowrap" style={{ fontWeight: 600, color: retColor(v) }}>{fmtAnnualized(v)}</span>
        ),
      }
    })),
    {
      title: '策略指令',
      dataIndex: 'strategy_quadrant',
      width: 130,
      render: (_v, r) => (
        <div>
          <QuadrantTag name={r.strategy_quadrant} color={r.quadrant_color} />
          <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 3 }}>仓位 {r.position_advice}</div>
        </div>
      ),
    },
    {
      title: '置信度',
      dataIndex: 'confidence',
      width: 100,
      className: 'hide-mobile',
      render: (c: string) => <span style={{ fontSize: 12 }}>{confidenceMark(c)}</span>,
    },
  ]

  return (
    <Table<EtfListItem>
      rowKey="etf_code"
      columns={columns}
      dataSource={data}
      loading={loading}
      size="small"
      scroll={{ x: 3000 }}
      sticky={{ offsetHeader: 64 }}
      pagination={{
        defaultPageSize: 20,
        showSizeChanger: true,
        pageSizeOptions: [20, 50, 100],
        showTotal: (total) => `共 ${total} 只 ETF`,
        hideOnSinglePage: false,
      }}
      onRow={(r) => ({
        onClick: () => navigate(`/etf/${r.etf_code}`),
        style: { cursor: 'pointer' },
      })}
    />
  )
}

function premiumColor(v: number | null): string {
  if (v == null) return '#cbd5e1'
  if (Math.abs(v) > 5) return scoreColor(10)
  if (Math.abs(v) > 3) return '#fb923c'
  if (v < 0) return '#22c55e'
  return '#475569'
}
