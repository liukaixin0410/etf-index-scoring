import { Card, Table, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { Performance, PerformanceHorizon } from '../api/types'
import { fmtAnnualized, fmtPctile, retColor, pctileColor } from '../utils/format'

export function PerformanceCard({ data, title = '历史回测（近 1–10 年）' }: {
  data: Performance | null
  title?: string
}) {
  if (!data) return null
  const columns: ColumnsType<PerformanceHorizon> = [
    { title: '期限', dataIndex: 'years', width: 96,
      render: (v: number, r) => `近${v}年` + (r.proxy ? ' *' : '') },
    { title: '年化收益率', dataIndex: 'annual_return', align: 'right', width: 110,
      sorter: (a, b) => (a.annual_return ?? -9) - (b.annual_return ?? -9),
      render: (v: number | null) => (
        <b style={{ color: retColor(v) }}>{fmtAnnualized(v)}</b>
      ) },
    { title: (
        <Tooltip title="当前收盘价在该区间全部交易日收盘价中的百分位：绿色＝处于区间低位（≤30%），红色＝高位（≥70%）；样本不足不显示">
          <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>价格分位</span>
        </Tooltip>
      ),
      dataIndex: 'price_pctile', align: 'right',
      sorter: (a, b) => (a.price_pctile ?? -1) - (b.price_pctile ?? -1),
      render: (v: number | null) => (
        <span style={{ color: pctileColor(v), fontWeight: v == null ? 400 : 600 }}>{fmtPctile(v)}</span>
      ) },
  ]
  return (
    <Card className="card fade-in-d3" style={{ marginBottom: 16 }} title={title}>
      <Table<PerformanceHorizon>
        rowKey="years"
        size="small"
        pagination={false}
        dataSource={data.horizons}
        columns={columns}
        scroll={{ x: 320 }}
      />
      <div style={{ marginTop: 8, fontSize: 11, color: '#94a3b8', lineHeight: 1.7 }}>
        年化收益率按区间首尾收盘价几何年化，价格分位为当前收盘在该区间的百分位；
        成立不足该年限或交易日样本不足显示「—」。行情数据截至 {data.as_of}。
        {data.proxy_note && <span>带 * 年限为{data.proxy_note}。</span>}
      </div>
    </Card>
  )
}
