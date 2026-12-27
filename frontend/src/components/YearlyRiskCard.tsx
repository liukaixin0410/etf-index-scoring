import { useMemo, type ReactNode } from 'react'
import { Card, Table, Tooltip } from 'antd'
import type { ColumnsType } from 'antd/es/table'
import type { Performance, YearlyRisk } from '../api/types'
import { fmtAnnualized, retColor } from '../utils/format'

const md = (iso: string | null) => (iso ? iso.slice(5) : '')

function DateLine({ children }: { children: ReactNode }) {
  return (
    <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 2, whiteSpace: 'nowrap', fontWeight: 400 }}>
      {children}
    </div>
  )
}

export function YearlyRiskCard({ data }: { data: Performance | null }) {
  // 默认年份降序：最新年份（含 YTD）排在最前；不修改后端原始数组
  const rows = useMemo(
    () => [...(data?.yearly ?? [])].sort((a, b) => b.year - a.year),
    [data],
  )
  if (rows.length === 0) return null
  const hasProxy = rows.some((r) => r.proxy)

  const columns: ColumnsType<YearlyRisk> = [
    { title: '年份', dataIndex: 'year', width: 96,
      sorter: (a, b) => a.year - b.year,
      defaultSortOrder: 'descend',
      render: (v: number, r) => `${v}${r.proxy ? ' *' : ''}` },
    { title: (
        <Tooltip title="完整年度：上年末收盘 → 本年末收盘的涨跌幅；最近一年为年初至今（YTD）；最早年份以当年首个交易日为基准">
          <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>年度涨跌幅</span>
        </Tooltip>
      ),
      dataIndex: 'year_return', align: 'right', width: 120,
      sorter: (a, b) => (a.year_return ?? 0) - (b.year_return ?? 0),
      render: (v: number | null) => (
        <b className="num-nowrap" style={{ color: retColor(v) }}>{fmtAnnualized(v)}</b>
      ) },
    { title: (
        <Tooltip title="年内“先出现峰值、后跌到谷值”的最大跌幅，按日收盘价计算；0 表示当年未跌破前期高点。数值下方为峰值日→谷底日（实际出现的交易日，显示月-日）">
          <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>年内最大回撤</span>
        </Tooltip>
      ),
      dataIndex: 'max_drawdown', align: 'right', width: 170,
      sorter: (a, b) => (a.max_drawdown ?? 0) - (b.max_drawdown ?? 0),
      render: (v: number | null, r: YearlyRisk) => (
        <div>
          <b className="num-nowrap" style={{ color: retColor(v) }}>{fmtAnnualized(v)}</b>
          {r.mdd_peak_date && r.mdd_trough_date && (
            <DateLine>峰 {md(r.mdd_peak_date)} → 谷 {md(r.mdd_trough_date)}</DateLine>
          )}
        </div>
      ) },
    { title: (
        <Tooltip title="年内「先出现低点、再涨到高点」的最大可实现涨幅：任一时点收盘相对此前最低收盘的最大涨幅，低点日期一定早于高点日期。数值下方为该区间的低点日→高点日（实际出现的交易日，显示月-日）；全年单边下跌、没有上涨区间时为 0 且不显示日期">
          <span style={{ borderBottom: '1px dashed #cbd5e1', cursor: 'help' }}>年内最大区间涨幅</span>
        </Tooltip>
      ),
      dataIndex: 'range_gain', align: 'right', width: 170,
      sorter: (a, b) => (a.range_gain ?? 0) - (b.range_gain ?? 0),
      render: (v: number | null, r: YearlyRisk) => (
        <div>
          <b className="num-nowrap" style={{ color: retColor(v) }}>{fmtAnnualized(v)}</b>
          {r.range_low_date && r.range_high_date && (
            <DateLine>低 {md(r.range_low_date)} → 高 {md(r.range_high_date)}</DateLine>
          )}
        </div>
      ) },
  ]

  return (
    <Card className="card fade-in-d3" style={{ marginBottom: 16 }} title="近 20 年年度涨跌幅 / 回撤 / 区间涨幅">
      <Table<YearlyRisk>
        rowKey="year"
        size="small"
        pagination={false}
        dataSource={rows}
        columns={columns}
        scroll={{ x: 620 }}
        showSorterTooltip={false}
      />
      <div style={{ marginTop: 8, fontSize: 11, color: '#94a3b8', lineHeight: 1.7 }}>
        按自然年统计，最近一年为年初至今（YTD，非完整年度）；
        年度涨跌幅为上年末收盘至本年末收盘（YTD 为最新收盘），
        最大回撤为年内峰值到之后谷值的最大跌幅（下方「峰→谷」为两个极值的实际交易日），
        区间涨幅为年内低点到之后高点的最大可实现涨幅（下方「低→高」为该区间两个实际交易日，低点必在高点之前；全年没有上涨区间时为 0、不显示日期）。
        上方「历史回测」的近 N 年从 N 年前那一年 1 月首个交易日起算（含今年），
        与本表以上一年末收盘为起点的自然年口径相差第一个交易日，不能直接连乘对齐；
        年化按 N 年复利开方，也不是各年度涨跌幅直接相加。
        {hasProxy && <span>带 * 年份以同源美股 ETF 日线近似。</span>}
      </div>
    </Card>
  )
}
