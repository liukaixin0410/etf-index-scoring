import { Collapse, Table, Tag } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { BreakdownDim, BreakdownIndicator } from '../api/types'
import { scoreColor } from '../theme/tokens'

const cols: ColumnsType<BreakdownIndicator> = [
  {
    title: '子指标',
    dataIndex: 'indicator',
    render: (t: string, r) => (
      <span>
        {t}
        {r.missing && <Tag color="default" style={{ marginLeft: 6, fontSize: 11 }}>缺失</Tag>}
      </span>
    ),
  },
  { title: '原始值', dataIndex: 'raw_value', render: (v: string | null) => v || '—' },
  {
    title: '单项分',
    dataIndex: 'sub_score',
    align: 'right',
    width: 90,
    sorter: (a, b) => (a.sub_score ?? -1) - (b.sub_score ?? -1),
    render: (v: number | null) =>
      v == null ? <span style={{ color: '#cbd5e1' }}>—</span>
        : <b style={{ color: scoreColor(v) }}>{v.toFixed(1)}</b>,
  },
  {
    title: '归一权重',
    dataIndex: 'weight',
    align: 'right',
    width: 90,
    render: (v: number | null) => (v == null ? '—' : `${(v * 100).toFixed(1)}%`),
  },
  {
    title: '加权贡献',
    dataIndex: 'contribution',
    align: 'right',
    width: 90,
    render: (v: number | null) =>
      v == null ? <span style={{ color: '#cbd5e1' }}>—</span>
        : <b>{v.toFixed(2)}</b>,
  },
]

// 完整计算链：按维度折叠，可下钻到原始值
export function BreakdownPanel({ breakdown }: { breakdown: BreakdownDim[] }) {
  return (
    <Collapse
      ghost
      items={breakdown.map((dim) => ({
        key: dim.dimension,
        label: (
          <span style={{ fontWeight: 600 }}>
            {dim.dimension}
            <span style={{ color: '#94a3b8', fontWeight: 400, marginLeft: 8, fontSize: 12 }}>
              {dim.indicators.length} 项子指标 · 点击展开计算链
            </span>
          </span>
        ),
        children: (
          <Table<BreakdownIndicator>
            rowKey={(r) => `${dim.dimension}-${r.indicator}`}
            columns={cols}
            dataSource={dim.indicators}
            pagination={false}
            size="small"
          />
        ),
      }))}
    />
  )
}
