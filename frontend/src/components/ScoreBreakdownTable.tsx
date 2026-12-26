import { Table, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { BreakdownDim, BreakdownIndicator } from '../api/types'

interface Row extends BreakdownIndicator {
  dim: string
  dim_score: number | null
  is_first: boolean
  dim_rowspan: number
}

// 全平铺开的评分计算链：按维度分组，一次看全 原始值 / 单项分 / 权重 / 加权贡献。
// 替代原来的「四维评分折叠表」和「完整计算链折叠表」，二者信息合并于此、不再折叠。
export function ScoreBreakdownTable({
  breakdown,
  dimScores,
}: {
  breakdown: BreakdownDim[]
  // 维度中文名 → 维度总分（指数页有；基金页可不传）
  dimScores?: Record<string, number | null | undefined>
}) {
  const rows: Row[] = []
  for (const d of breakdown ?? []) {
    const dimScore = dimScores?.[d.dimension] ?? null
    const list = d.indicators ?? []
    list.forEach((ind, i) => {
      rows.push({
        ...ind,
        dim: d.dimension,
        dim_score: dimScore,
        is_first: i === 0,
        dim_rowspan: list.length,
      })
    })
  }

  const columns: ColumnsType<Row> = [
    {
      title: '评分维度',
      dataIndex: 'dim',
      width: 132,
      fixed: 'left',
      render: (v: string, r: Row) => r.is_first ? (
        <div style={{ fontWeight: 700, color: '#0f172a' }}>
          <div>{v}</div>
          {r.dim_score != null && (
            <div style={{ fontSize: 12, fontWeight: 600, color: '#0369a1', marginTop: 2 }}>
              维度分 {r.dim_score.toFixed(1)}
            </div>
          )}
        </div>
      ) : null,
      onCell: (r) => ({ rowSpan: r.is_first ? r.dim_rowspan : 0 }),
    },
    { title: '子指标', dataIndex: 'indicator', width: 190 },
    {
      title: '原始值',
      dataIndex: 'raw_value',
      width: 120,
      align: 'center',
      render: (v: string | null) => v ?? <span style={{ color: '#cbd5e1' }}>—</span>,
    },
    {
      title: '单项得分',
      dataIndex: 'sub_score',
      width: 96,
      align: 'center',
      sorter: (a, b) => (a.sub_score ?? -1) - (b.sub_score ?? -1),
      render: (v: number | null) => {
        if (v == null) return <span style={{ color: '#cbd5e1' }}>—</span>
        const color = v >= 70 ? '#16a34a' : v >= 50 ? '#0369a1' : v >= 30 ? '#ca8a04' : '#dc2626'
        return <span style={{ fontWeight: 700, color }}>{v.toFixed(1)}</span>
      },
    },
    {
      title: '权重',
      dataIndex: 'weight',
      width: 84,
      align: 'center',
      sorter: (a, b) => (a.weight ?? -1) - (b.weight ?? -1),
      render: (v: number | null) => {
        if (v == null) return <span style={{ color: '#cbd5e1' }}>—</span>
        // 后端权重为小数（0.3529），展示为百分比
        return <span style={{ fontVariantNumeric: 'tabular-nums' }}>{(v * 100).toFixed(1)}%</span>
      },
    },
    {
      title: (
        <Tooltip title="单项得分 × 权重，即该指标对最终综合分的实际贡献；所有维度贡献相加得到综合评分。">
          <span style={{ borderBottom: '1px dashed #94a3b8' }}>加权贡献</span>
        </Tooltip>
      ),
      dataIndex: 'contribution',
      width: 100,
      align: 'center',
      sorter: (a, b) => (a.contribution ?? -1) - (b.contribution ?? -1),
      render: (v: number | null, r: Row) => {
        if (r.missing) {
          return <span style={{ color: '#dc2626', fontWeight: 600 }}>数据缺失</span>
        }
        if (v == null) return <span style={{ color: '#cbd5e1' }}>—</span>
        return <span style={{ fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>{v.toFixed(2)}</span>
      },
    },
  ]

  return (
    <Table<Row>
      size="small"
      rowKey={(r) => `${r.dim}-${r.indicator}`}
      columns={columns}
      dataSource={rows}
      pagination={false}
      scroll={{ x: 722 }}
      bordered
    />
  )
}
