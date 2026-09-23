// PRD v5.4.2 颜色系统（严格执行）
export const COLORS = {
  strong: '#22C55E', // 强烈关注 / 高分 ≥80
  good: '#4ADE80', // 偏多 / 可操作 60-80
  neutral: '#FACC15', // 中性 40-60
  weak: '#FB923C', // 偏弱 / 谨慎 20-40
  avoid: '#EF4444', // 回避 / 不操作 <20
  goldenStart: '#F59E0B', // 黄金窗口渐变起
  goldenEnd: '#FCD34D', // 黄金窗口渐变止
  left: '#3B82F6', // 左侧机会
  trend: '#F97316', // 趋势追高
  double: '#DC2626', // 双重警告
} as const

// 综合评分 → 颜色
export function scoreColor(score: number | null | undefined): string {
  if (score === null || score === undefined) return '#CBD5E1'
  if (score >= 80) return COLORS.strong
  if (score >= 60) return COLORS.good
  if (score >= 40) return COLORS.neutral
  if (score >= 20) return COLORS.weak
  return COLORS.avoid
}

// 四象限颜色（以后端返回 quadrant_color 为准，这里做回退映射）
export const QUADRANT_COLOR: Record<string, string> = {
  右侧进攻: COLORS.strong,
  左侧布局: COLORS.left,
  趋势投机: COLORS.trend,
  双重回避: COLORS.double,
}

export function quadrantColor(name?: string | null, fallback?: string | null): string {
  if (name && QUADRANT_COLOR[name]) return QUADRANT_COLOR[name]
  return fallback || '#94A3B8'
}

// 估值-动量信号颜色
export const SIGNAL_COLOR: Record<string, string> = {
  黄金窗口: COLORS.goldenStart,
  左侧机会: COLORS.left,
  趋势追高: COLORS.trend,
  双重警告: COLORS.double,
  均衡区: '#94A3B8',
}

export const DIM_META = [
  { key: 'valuation', label: '估值' },
  { key: 'tech', label: '技术' },
  { key: 'fund', label: '资金' },
  { key: 'macro', label: '宏观' },
] as const
