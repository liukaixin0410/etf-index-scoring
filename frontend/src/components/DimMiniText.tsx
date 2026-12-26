import type { DimScores } from '../api/types'
import { scoreColor, DIM_META } from '../theme/tokens'

// 排行榜表格中的四维简版：纯文字 + 数字（不放图），2×2 紧凑排列
export function DimMiniText({ dims }: { dims: DimScores }) {
  return (
    <div className="dim-mini-text">
      {DIM_META.map((m) => {
        const v = dims[m.key as keyof DimScores]
        return (
          <div key={m.key} className="dim-mini-cell">
            <span className="dim-mini-label">{m.label}</span>
            <span
              className="dim-mini-value"
              style={{ color: v == null ? '#9ca3af' : scoreColor(v) }}
            >
              {v == null ? '—' : v.toFixed(1)}
            </span>
          </div>
        )
      })}
    </div>
  )
}
