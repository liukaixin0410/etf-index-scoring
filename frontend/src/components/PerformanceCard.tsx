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
        <Tooltip title="近 N 年＝从 N 年前那一年 1 月第一个交易日收盘起，到最新交易日收盘（含今年）；年化按 N 年几何复利开方（区间实际不足 N 年也按 N 开方，近1年即区间累计涨跌）。每个年限的真实起止日期列在下方。">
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
        <Tooltip title="最新收盘价在该区间（N 年前 1 月首个交易日至今，含今年）全部交易日收盘价中的百分位：绿色＝处于区间低位（≤30%），红色＝高位（≥70%）；样本不足不显示。">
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
        口径：近 N 年自 N 年前那一年 1 月首个交易日收盘算至最新交易日（含今年），
        年化按 N 年几何复利开方（近 1 年即今年首个交易日至今的涨跌）；
        指数/基金成立晚于起点年时，自实际首个交易日起算，真实起止日期如上。
        成立不足该年限或交易日样本不足显示「—」。行情数据截至 {data.as_of}。
        与下方逐年表口径不同：逐年表「今年以来」以上一年末收盘为起点，本表近 1 年以今年首个交易日收盘为起点，
        两者可能相差第一个交易日的涨跌，不能直接划等号；年化也不是各年涨跌直接相加。
        {data.proxy_note && <span>带 * 年限为{data.proxy_note}。</span>}
        {usesIndex && <span> 基金自身日线停更时，近 1 年也会与 2 年以上周期一样采用其跟踪指数日线计算，区间日期以指数交易日为准。</span>}
      </div>
    </Card>
  )
}
