import { scoreColor } from '../theme/tokens'
import { fmtScore } from '../utils/format'

interface Props {
  value: number | null | undefined
  digits?: number
  size?: number
  suffix?: string
}

// 带评分色的数字
export function ScoreText({ value, digits = 1, size = 15, suffix }: Props) {
  if (value === null || value === undefined) {
    return <span style={{ color: '#cbd5e1' }}>—</span>
  }
  return (
    <span
      className="score-cell"
      style={{ color: scoreColor(value), fontSize: size, fontWeight: 800 }}
    >
      {fmtScore(value, digits)}
      {suffix && <span style={{ fontSize: size * 0.6, color: '#94a3b8', marginLeft: 2 }}>{suffix}</span>}
    </span>
  )
}
