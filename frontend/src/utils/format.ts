// 数值 / 文本格式化工具

export function fmtScore(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined) return '—'
  return v.toFixed(digits)
}

// 确定性系数 0~1
export function fmtCert(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return v.toFixed(2)
}

// 权重百分比（后端 weight 存的是百分比如 4.012）
export function fmtWeight(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return `${v.toFixed(2)}%`
}

// 涨跌幅（小数 → 百分比，带正负号）
export function fmtPctChange(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const pct = v * 100
  return `${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%`
}

// 成交额（元）→ 亿/万
export function fmtTurnover(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  if (v >= 1e8) return `${(v / 1e8).toFixed(2)}亿`
  if (v >= 1e4) return `${(v / 1e4).toFixed(0)}万`
  return v.toFixed(0)
}

// 基金规模（亿元）
export function fmtScaleYi(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return `${v.toFixed(2)}亿`
}

// 溢价率（后端 premium_pct 已是百分比数值，如 11.5）
export function fmtPremiumPct(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`
}

export function fmtSpreadBp(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return `${v.toFixed(1)}BP`
}

// 年化收益率（小数 → 百分比，带正负号；成立不足年限为 null 显示 —）
export function fmtAnnualized(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const pct = v * 100
  return `${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%`
}

// 收益配色（A 股惯例：红涨绿跌）
export function retColor(v: number | null | undefined): string {
  if (v === null || v === undefined) return '#cbd5e1'
  return v > 0 ? '#dc2626' : v < 0 ? '#16a34a' : '#475569'
}

// 成分股最新价（细价股保留 3 位小数）
export function fmtPrice(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  return v < 1 ? v.toFixed(3) : v.toFixed(2)
}

// 历史分位（0-100）；保留 1 位小数，避免 99.7% 被取整显示成 100%（看起来像恰好等于历史极值）
export function fmtPctile(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined) return '—'
  return `${v.toFixed(digits)}%`
}

// 分位配色：<30% 低估绿、>70% 高估红、其间中性灰
export function pctileColor(v: number | null | undefined): string {
  if (v === null || v === undefined) return '#cbd5e1'
  if (v <= 30) return '#16a34a'
  if (v >= 70) return '#dc2626'
  return '#64748b'
}

// 置信度 → 中文标记
export function confidenceMark(c: string | null | undefined): string {
  if (c === 'high') return '✅ 数据完整'
  if (c === 'mid') return '⚪ 置信度中等'
  if (c === 'low') return '⚠️ 置信度较低'
  return '—'
}
