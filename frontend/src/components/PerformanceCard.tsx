import { Card, Table, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { Performance, PerformanceHorizon } from '../api/types'
import { fmtAnnualized, fmtPctile, retColor, pctileColor } from '../utils/format'

export function PerformanceCard({ data, title = '历史回测（近 1–20 年）' }: {
  data: Performance | null
  title?: string
}) {
  if (!data) return null
  const usesIndex = data.horizons.some((h) => h.source === 'index')
  const columns: ColumnsType<PerformanceHorizon> = [
    { title: (
        <Tooltip title="滚动窗口的实际起止交易日：截止日为最新交易日，起点为截止日往前推 N 年最接近的交易日。与下方按自然年（上年末收盘起算）统计的年度涨跌起止日可能相差几个交易日，两个口径的数字不能直接相加。">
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
        <Tooltip title="当前收盘价在该区间全部交易日收盘价中的百分位：绿色＝处于区间低位（≤30%），红色＝高位（≥70%）；样本不足不显示">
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
        年化按期限下方所示滚动窗口的首尾收盘价几何年化（利滚利，不是各年涨跌相加）；
        下方逐年表按自然年统计，起点为上年末收盘，两表起止日可能相差几个交易日，数字请勿直接相加。
        成立不足该年限或交易日样本不足显示「—」。行情数据截至 {data.as_of}。
        {data.proxy_note && <span>带 * 年限为{data.proxy_note}。</span>}
        {usesIndex && <span> 基金 2 年以上周期采用其跟踪指数日线计算，区间日期以指数交易日为准。</span>}
      </div>
    </Card>
  )
}
