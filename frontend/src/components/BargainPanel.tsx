import { Progress } from 'antd'
import { scoreColor } from '../theme/tokens'
import { fmtScore } from '../utils/format'
import { SoftTag } from './Kpi'

interface Props {
  score: number | null
  grade?: string | null
  safety: number | null
  oversold: number | null
  capital: number | null
  // 嵌入详情页 KPI 窄卡片时使用竖排紧凑布局，避免进度条横向溢出
  compact?: boolean
}

const FACTORS = [
  { key: 'safety', label: '估值安全边际' },
  { key: 'oversold', label: '超跌程度' },
  { key: 'capital', label: '抄底资金' },
] as const

// 买入时机分：独立逆向指标（越跌/越便宜/有资金流入 → 越高）
export function BargainPanel({ score, grade, safety, oversold, capital, compact = false }: Props) {
  const vals = { safety, oversold, capital }
  const color = scoreColor(score)

  if (compact) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{ fontSize: 30, fontWeight: 800, color, lineHeight: 1 }}>
            {fmtScore(score, 0)}
          </div>
          <div>
            <div style={{ fontSize: 12, color: '#64748b' }}>买入时机分</div>
            {grade && <SoftTag color={color} style={{ marginTop: 3 }}>{grade}</SoftTag>}
          </div>
        </div>
        <div style={{ width: '100%', minWidth: 0 }}>
          {FACTORS.map((f) => {
            const v = vals[f.key]
            return (
              <div key={f.key} style={{ marginBottom: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: '#475569', marginBottom: 2 }}>
                  <span>{f.label}</span>
                  <b style={{ color: scoreColor(v) }}>{fmtScore(v, 0)}</b>
                </div>
                <Progress
                  percent={v ?? 0}
                  showInfo={false}
                  size="small"
                  strokeColor={scoreColor(v)}
                  trailColor="#eef2f7"
                />
              </div>
            )
          })}
        </div>
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', gap: 20, flexWrap: 'wrap', alignItems: 'center' }}>
      <div style={{ textAlign: 'center', minWidth: 110 }}>
        <div style={{ fontSize: 34, fontWeight: 800, color, lineHeight: 1 }}>
          {fmtScore(score, 0)}
        </div>
        <div style={{ fontSize: 12, color: '#64748b', marginTop: 4 }}>买入时机分</div>
        {grade && <SoftTag color={color} style={{ marginTop: 6 }}>{grade}</SoftTag>}
      </div>
      <div style={{ flex: 1, minWidth: 240 }}>
        {FACTORS.map((f) => {
          const v = vals[f.key]
          return (
            <div key={f.key} style={{ marginBottom: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: '#475569', marginBottom: 2 }}>
                <span>{f.label}</span>
                <b style={{ color: scoreColor(v) }}>{fmtScore(v, 0)}</b>
              </div>
              <Progress
                percent={v ?? 0}
                showInfo={false}
                size="small"
                strokeColor={scoreColor(v)}
                trailColor="#eef2f7"
              />
            </div>
          )
        })}
      </div>
    </div>
  )
}
