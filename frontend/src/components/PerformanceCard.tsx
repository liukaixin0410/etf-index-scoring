import { Card, Table, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { Performance, PerformanceHorizon } from '../api/types'
import { fmtAnnualized, fmtPctile, retColor, pctileColor } from '../utils/format'

export function PerformanceCard({ data, title = '历史回测（近 1–20 个完整年度）' }: {
  data: Performance | null
  title?: string
}) {
  if (!data) return null
  const usesIndex = data.horizons.some((h) => h.source === 'index')
  const columns: ColumnsType<PerformanceHorizon> = [
    { title: (
        <Tooltip title="按最近 N 个完整自然年（不含当前未结束年度）统计：起点为 N 年前那一年的最后一个交易日，终点为上一完整年度的最后一个交易日（如当前为2026年12月，近1年即2024年末→2025年末）。">
          <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>期限 / 实际区间</span>
        </Tooltip>
      ),
      dataIndex: 'years', width: 178,
      render: (v: number, r) => (
        <div>
          <div style={{ fontWeight: 600 }}>近{v}年{r.proxy ? ' *' : ''}</div>
          {r.start_date && r.end_date && (
            <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 2, whiteSpace: 'nowrap' }}>
              {r.start_date} → {r.end_date}
            </div>
          )}
        </div>
      ) },
    { title: '年化收益率', dataIndex: 'annual_return', align: 'right', width: 110,
      sorter: (a, b) => (a.annual_return ?? -9) - (b.annual_return ?? -9),
      render: (v: number | null) => (
        <b className="num-nowrap" style={{ color: retColor(v) }}>{fmtAnnualized(v)}</b>
      ) },
    { title: (
        <Tooltip title="区间终点（上一完整年度末）收盘价在该完整年度区间全部交易日收盘价中的百分位：绿色＝处于区间低位（≤30%），红色＝高位（≥70%）；样本不足不显示。今年数据不计入。">
          <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>价格分位</span>
        </Tooltip>
      ),
      dataIndex: 'price_pctile', align: 'right', width: 110,
      sorter: (a, b) => (a.price_pctile ?? -1) - (b.price_pctile ?? -1),
      render: (v: number | null) => (
        <span className="num-nowrap" style={{ color: pctileColor(v), fontWeight: v == null ? 400 : 600 }}>{fmtPctile(v)}</span>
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
        scroll={{ x: 398 }}
      />
      <div style={{ marginTop: 8, fontSize: 11, color: '#94a3b8', lineHeight: 1.7 }}>
        口径为最近 N 个完整自然年（不含当前未结束年度）：年化按区间首尾（均为年末交易日）收盘价几何复利计算，
        与下方逐年表的各年度涨跌幅可互相印证（N 年年化＝各年度涨跌幅连乘后开 N 次方），不是各年涨跌直接相加。
        成立不足该年限或交易日样本不足显示「—」。行情数据截至 {data.as_of}（年度区间截止到上一完整年末）。
        {data.proxy_note && <span>带 * 年限为{data.proxy_note}。</span>}
        {usesIndex && <span> 基金 2 年以上周期采用其跟踪指数日线计算，区间日期以指数交易日为准。</span>}
      </div>
    </Card>
  )
}
