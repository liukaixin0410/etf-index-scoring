import type { ReactNode } from 'react'

// 详情页 KPI 总览条里的小指标单元：标签 + 大数值 + 可选副说明
export function KpiItem({
  label,
  value,
  sub,
  tone,
  tip,
}: {
  label: ReactNode
  value: ReactNode
  sub?: ReactNode
  tone?: string
  tip?: ReactNode
}) {
  return (
    <div className="kpi-item">
      <div className="kpi-label">
        <span>{label}</span>
        {tip}
      </div>
      <div className="kpi-value" style={tone ? { color: tone } : undefined}>{value}</div>
      {sub != null && <div className="kpi-sub">{sub}</div>}
    </div>
  )
}

// KPI 条里的信号小块（估值动量 / 健康度 / 排名等）
export function KpiBlock({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="kpi-block">
      <div className="kpi-label" style={{ marginBottom: 6 }}>{title}</div>
      {children}
    </div>
  )
}
