import { Collapse, Progress, Tag } from 'antd'
import type { BreakdownDim, DimScores } from '../api/types'
import { scoreColor } from '../theme/tokens'
import { fmtScore } from '../utils/format'

const DIMS: { key: keyof DimScores; label: string; breakName: string }[] = [
  { key: 'valuation', label: '估值面', breakName: '估值面' },
  { key: 'tech', label: '技术面', breakName: '技术面' },
  { key: 'fund', label: '资金面', breakName: '资金面' },
  { key: 'macro', label: '宏观适配性', breakName: '宏观适配性' },
]

// 指数详情：四维度评分条，点击展开该维度子指标
export function DimBars({ dims, breakdown }: { dims: DimScores; breakdown: BreakdownDim[] }) {
  const breakMap = new Map(breakdown.map((b) => [b.dimension, b]))

  return (
    <Collapse
      accordion
      ghost
      items={DIMS.map((d) => {
        const v = dims[d.key]
        const bd = breakMap.get(d.breakName)
        return {
          key: d.key,
          label: (
            <div style={{ flex: 1, paddingRight: 12 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                <span style={{ fontWeight: 600, fontSize: 13 }}>{d.label}</span>
                <b style={{ color: scoreColor(v), fontSize: 13 }}>{fmtScore(v, 1)}</b>
              </div>
              <Progress
                percent={v ?? 0}
                showInfo={false}
                size="small"
                strokeColor={scoreColor(v)}
                trailColor="#eef2f7"
              />
            </div>
          ),
          children: bd ? (
            <table style={{ width: '100%', fontSize: 12.5, borderCollapse: 'collapse' }}>
              <tbody>
                {bd.indicators.map((ind) => (
                  <tr key={ind.indicator} style={{ borderBottom: '1px dashed #eef2f7' }}>
                    <td style={{ padding: '6px 4px', color: '#475569' }}>
                      {ind.indicator}
                      {ind.missing && <Tag color="default" style={{ marginLeft: 6, fontSize: 10 }}>缺失</Tag>}
                    </td>
                    <td style={{ padding: '6px 4px', color: '#94a3b8', maxWidth: 220 }}>{ind.raw_value || '—'}</td>
                    <td style={{ padding: '6px 4px', textAlign: 'right', fontWeight: 700, color: scoreColor(ind.sub_score), whiteSpace: 'nowrap' }}>
                      {ind.sub_score == null ? '—' : ind.sub_score.toFixed(1)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <span style={{ color: '#94a3b8', fontSize: 12 }}>无子指标明细</span>,
        }
      })}
    />
  )
}
