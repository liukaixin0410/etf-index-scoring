import { Table, Tag, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { useNavigate } from 'react-router-dom'
import type { IndexListItem } from '../api/types'
import { ScoreText } from './ScoreText'
import { QuadrantTag } from './QuadrantTag'
import { SoftTag } from './Kpi'
import { DimMiniText } from './DimMiniText'
import { SIGNAL_COLOR, quadrantColor } from '../theme/tokens'
import { fmtCert, confidenceMark, fmtAnnualized, retColor } from '../utils/format'

export function IndexTable({ data, loading }: { data: IndexListItem[]; loading: boolean }) {
  const navigate = useNavigate()

  const columns: ColumnsType<IndexListItem> = [
    {
      title: '#',
      dataIndex: 'rank',
      width: 52,
      align: 'center',
      render: (r: number | null) => (
        <span style={{ fontWeight: 700, color: r && r <= 3 ? '#f59e0b' : '#94a3b8' }}>{r ?? '—'}</span>
      ),
    },
    {
      title: '指数名称',
      dataIndex: 'index_name',
      width: 200,
      fixed: 'left',
      render: (_v, r) => (
        <div>
          <div style={{ fontWeight: 600 }}>{r.index_name}</div>
          <div style={{ marginTop: 2 }}>
            <Tag style={{ fontSize: 11, margin: 0, borderRadius: 4 }}>{r.market}</Tag>
            <Tag style={{ fontSize: 11, margin: '0 0 0 4px', borderRadius: 4 }}>{r.index_type}</Tag>
          </div>
        </div>
      ),
    },
    {
      title: '综合评分',
      dataIndex: 'total_score',
      width: 100,
      align: 'center',
      sorter: (a, b) => (a.total_score ?? -1) - (b.total_score ?? -1),
      defaultSortOrder: 'descend',
      render: (v: number) => (
        <div>
          <ScoreText value={v} size={18} />
          <div style={{ fontSize: 11, color: '#94a3b8' }}>{r_grade(v)}</div>
        </div>
      ),
    },
    {
      title: (
        <Tooltip title="买入时机分：独立逆向指标，越跌 / 越便宜 / 有资金流入则越高，与综合分口径不同">
          买入时机
        </Tooltip>
      ),
      dataIndex: 'bargain_score',
      width: 96,
      align: 'center',
      sorter: (a, b) => (a.bargain_score ?? -1) - (b.bargain_score ?? -1),
      render: (v: number | null, r) => (
        <div>
          <ScoreText value={v} size={18} digits={0} />
          <div style={{ fontSize: 11, color: '#94a3b8' }}>{r.bargain_grade ?? ''}</div>
        </div>
      ),
    },
    {
      title: '确定性',
      dataIndex: 'certainty_factor',
      width: 90,
      align: 'center',
      sorter: (a, b) => (a.certainty_factor ?? -1) - (b.certainty_factor ?? -1),
      render: (v: number) => (
        <span className="num-nowrap" style={{ fontWeight: 700, color: certColor(v) }}>{fmtCert(v)}</span>
      ),
    },
    {
      title: '策略指令',
      dataIndex: 'strategy_quadrant',
      width: 130,
      render: (_v, r) => (
        <div>
          <QuadrantTag name={r.strategy_quadrant} color={r.quadrant_color} />
          <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 3 }}>
            仓位 {r.position_advice}
          </div>
        </div>
      ),
    },
    {
      title: '四维简版',
      key: 'dims',
      width: 140,
      className: 'hide-mobile',
      render: (_v, r) => <DimMiniText dims={r.dims} />,
    },
    {
      title: '估值-动量',
      dataIndex: 'quadrant_signal',
      width: 110,
      className: 'hide-mobile',
      render: (s: string) => (
        <SoftTag color={SIGNAL_COLOR[s] || '#6b7280'} style={{ margin: 0 }}>
          {s || '均衡区'}
        </SoftTag>
      ),
    },
    ...([...Array(20)].map((_, i) => i + 1).map((n): ColumnsType<IndexListItem>[number] => ({
      title: (
        <Tooltip title={`近 ${n} 年：从 ${n} 年前那一年 1 月第一个交易日收盘到最新交易日（含今年），按 ${n} 年复利开方年化；成立晚于起点年时自实际首个交易日起算。`}>
          <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>近{n}年年化</span>
        </Tooltip>
      ),
      dataIndex: `ret_${n}y` as 'ret_1y',
      key: `ret_${n}y`,
      width: 92,
      align: 'center',
      className: 'hide-mobile',
      sorter: (a, b) =>
        (((a as unknown as Record<string, number | null>)[`ret_${n}y`]) ?? -9) -
        (((b as unknown as Record<string, number | null>)[`ret_${n}y`]) ?? -9),
      render: (v: number | null) => (
        <span className="num-nowrap" style={{ fontWeight: 600, color: retColor(v) }}>{fmtAnnualized(v)}</span>
      ),
    }))),
    {
      title: '最佳 ETF',
      key: 'best_etf',
      width: 150,
      className: 'hide-mobile',
      render: (_v, r) =>
        r.best_etf ? (
          <Tooltip title={`${r.best_etf.etf_name}（综合 ${r.best_etf.etf_total_score?.toFixed(1)} 分）`}>
            <div>
              <span style={{ fontSize: 15 }}>{r.best_etf.badge.emoji}</span>
              <span style={{ marginLeft: 6, fontSize: 12 }}>
                {r.best_etf.badge.text}
              </span>
            </div>
          </Tooltip>
        ) : <span style={{ color: '#cbd5e1' }}>—</span>,
    },
    {
      title: '置信度',
      dataIndex: 'confidence',
      width: 110,
      className: 'hide-mobile',
      render: (c: string) => <span style={{ fontSize: 12 }}>{confidenceMark(c)}</span>,
    },
  ]

  return (
    <Table<IndexListItem>
      rowKey="index_code"
      columns={columns}
      dataSource={data}
      loading={loading}
      size="small"
      scroll={{ x: 2868 }}
      sticky={{ offsetHeader: 64 }}
      pagination={{
        defaultPageSize: 20,
        showSizeChanger: true,
        pageSizeOptions: [20, 50, 100],
        showTotal: (total) => `共 ${total} 只指数`,
        hideOnSinglePage: false,
      }}
      onRow={(r) => ({
        onClick: () => navigate(`/index/${r.index_code}`),
        style: { cursor: 'pointer' },
      })}
    />
  )
}

function r_grade(v: number | null): string {
  if (v == null) return ''
  if (v >= 80) return '强烈关注'
  if (v >= 60) return '偏多'
  if (v >= 40) return '中性'
  if (v >= 20) return '偏弱'
  return '回避'
}

function certColor(v: number | null): string {
  if (v == null) return '#cbd5e1'
  if (v >= 0.7) return quadrantColor('右侧进攻')
  if (v >= 0.5) return '#f59e0b'
  return '#94a3b8'
}
