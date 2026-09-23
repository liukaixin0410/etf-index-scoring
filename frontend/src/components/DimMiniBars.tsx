import { Tooltip } from 'antd'
import type { DimScores } from '../api/types'
import { scoreColor, DIM_META } from '../theme/tokens'

// 排行榜表格中的四维迷你评分条
export function DimMiniBars({ dims }: { dims: DimScores }) {
  return (
    <div className="dim-mini">
      {DIM_META.map((m) => {
        const v = dims[m.key as keyof DimScores]
        const h = v == null ? 0 : Math.max(6, (v / 100) * 34)
        return (
          <Tooltip key={m.key} title={`${m.label}面 ${v == null ? '数据缺失' : v.toFixed(1) + ' 分'}`}>
            <div className="dim-mini-item">
              <div className="dim-mini-bar">
                <div
                  className="dim-mini-fill"
                  style={{ height: h, background: scoreColor(v) }}
                />
              </div>
              <span className="dim-mini-label">{m.label}</span>
            </div>
          </Tooltip>
        )
      })}
    </div>
  )
}
