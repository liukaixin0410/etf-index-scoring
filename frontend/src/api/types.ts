// 与后端 FastAPI 接口响应对应的类型定义

export interface DimScores {
  valuation: number | null
  tech: number | null
  fund: number | null
  macro: number | null
}

export interface PremiumBadge {
  status: string
  emoji: string
  text: string
  tone: 'success' | 'warning' | 'error'
}

export interface BestEtf {
  etf_code: string
  etf_name: string
  etf_total_score: number | null
  fund_quality_score: number | null
  premium_status: string
  badge: PremiumBadge
}

export interface IndexListItem {
  rank: number | null
  rank_market: number | null
  index_code: string
  index_name: string
  index_type: string | null
  market: string | null
  asset_class: string | null
  total_score: number | null
  vertical_score: number | null
  horizontal_score: number | null
  dims: DimScores
  certainty_factor: number | null
  strategy_quadrant: string | null
  quadrant_color: string | null
  position_advice: string | null
  quadrant_signal: string | null
  grade_label: string | null
  grade_color: string | null
  confidence: string | null
  missing_count: number | null
  health_penalty: boolean
  health_status: string | null
  bargain_score: number | null
  bargain_grade: string | null
  ret_1y: number | null
  ret_2y: number | null
  ret_3y: number | null
  ret_4y: number | null
  ret_5y: number | null
  ret_6y: number | null
  ret_7y: number | null
  ret_8y: number | null
  ret_9y: number | null
  ret_10y: number | null
  ret_11y: number | null
  ret_12y: number | null
  ret_13y: number | null
  ret_14y: number | null
  ret_15y: number | null
  ret_16y: number | null
  ret_17y: number | null
  ret_18y: number | null
  ret_19y: number | null
  ret_20y: number | null
  best_etf: BestEtf | null
  score_date: string | null
}

export interface EtfListItem {
  etf_code: string
  etf_name: string
  index_code: string | null
  index_name: string | null
  index_type: string | null
  etf_type: string | null
  market: string | null
  fund_scale: number | null
  ret_1y: number | null
  ret_2y: number | null
  ret_3y: number | null
  ret_4y: number | null
  ret_5y: number | null
  ret_6y: number | null
  ret_7y: number | null
  ret_8y: number | null
  ret_9y: number | null
  ret_10y: number | null
  ret_11y: number | null
  ret_12y: number | null
  ret_13y: number | null
  ret_14y: number | null
  ret_15y: number | null
  ret_16y: number | null
  ret_17y: number | null
  ret_18y: number | null
  ret_19y: number | null
  ret_20y: number | null
  fund_quality_score: number | null
  etf_total_score: number | null
  premium: number | null
  premium_pct: number | null
  premium_status: string | null
  premium_badge: PremiumBadge
  spread_bp: number | null
  spread_status: string | null
  turnover: number | null
  strategy_quadrant: string | null
  quadrant_color: string | null
  position_advice: string | null
  grade_label: string | null
  grade_color: string | null
  confidence: string | null
  missing_count: number | null
  score_date: string | null
}

export interface StrategyTab {
  key: string
  label: string
}

export interface Mismatch {
  index_code: string
  index_name: string
  index_total: number | null
  best_etf_code: string
  best_etf_name: string
  best_etf_total: number | null
  premium_status: string
  badge: PremiumBadge
}

export interface TopResponse {
  view: 'index' | 'etf' | 'compare'
  strategy: string
  order_by: string
  order_dir: 'asc' | 'desc'
  meta: {
    score_date: string | null
    etf_score_date: string | null
    index_count: number
    etf_count: number
    strategy_tabs: StrategyTab[]
  }
  banner: {
    index_code: string
    index_name: string
    total_score: number | null
    strategy_quadrant: string | null
    quadrant_color: string | null
    position_advice: string | null
    grade_label: string | null
  } | null
  indexes: IndexListItem[]
  etfs: EtfListItem[]
  mismatches: Mismatch[]
}

export interface BreakdownIndicator {
  indicator: string
  raw_value: string | null
  sub_score: number | null
  weight: number | null
  contribution: number | null
  missing: boolean
}

export interface BreakdownDim {
  dimension: string
  indicators: BreakdownIndicator[]
}

export interface IndexComponent {
  component_code: string
  component_name: string
  weight: number | null
  rank_in_index: number | null
  pe_percentile: number | null
  return_20d: number | null
  day_change: number | null
  pe: number | null
  price: number | null
  price_pctile_1y: number | null
  pe_pctile_1y: number | null
  pb: number | null
  pb_pctile_1y: number | null
  is_loss: boolean | null
  performance?: StockHorizon[] | null
}

export interface StockHorizon {
  years: number
  annual_return: number | null
  price_pctile: number | null
  samples: number
}

export interface IndexMethodology {
  index_full_name: string | null
  publisher: string | null
  base_date: string | null
  base_point: string | null
  publish_date: string | null
  rebalance_freq: string | null
  cons_number: number | null
  methodology: string | null
  methodology_url: string | null
}

export interface PerformanceHorizon {
  years: number
  annual_return: number | null
  price_pctile: number | null
  samples: number
  proxy: boolean
  start_date?: string | null
  end_date?: string | null
  source?: 'etf' | 'index' | string
}

export interface YearlyRisk {
  year: number
  year_return: number | null
  max_drawdown: number | null
  range_gain: number | null
  samples: number
  proxy: boolean
  mdd_peak_date: string | null
  mdd_trough_date: string | null
  range_low_date: string | null
  range_high_date: string | null
}

export interface Performance {
  as_of: string
  horizons: PerformanceHorizon[]
  yearly?: YearlyRisk[] | null
  price_history?: [string, number][] | null
  proxy_note: string | null
}

export interface IndexDetail {
  info: {
    index_code: string
    index_name: string
    index_type: string | null
    market: string | null
    asset_class: string | null
    update_date: string | null
  }
  methodology: IndexMethodology
  score: IndexListItem
  bargain: {
    score: number | null
    grade: string | null
    safety: number | null
    oversold: number | null
    capital: number | null
  }
  health: { penalty: boolean; status: string | null }
  ranking: {
    rank_all: number | null
    rank_market: number | null
    total_universe: number
    market_universe: number
  }
  components: IndexComponent[]
  related_etfs: EtfListItem[]
  performance: Performance | null
  breakdown: BreakdownDim[]
  score_date: string
}

export interface SpreadThreshold {
  limit_bp: number
  step_bp: number
  deduct_points: number
  note?: string
}

export interface TrackingIndexBrief {
  index_code: string
  index_name: string
  index_type: string | null
  market: string | null
  total_score: number | null
  certainty_factor: number | null
  strategy_quadrant: string | null
  quadrant_color: string | null
  grade_label: string | null
  grade_color: string | null
}

export interface EtfDetail {
  info: {
    etf_code: string
    etf_name: string
    index_code: string | null
    etf_type: string | null
    market: string | null
    fund_scale: number | null
    list_date: string | null
    fee_rate: number | null
    ret_1y: number | null
    ret_3y: number | null
    ret_5y: number | null
    ret_10y: number | null
  }
  score: EtfListItem
  premium_badge: PremiumBadge
  spread: {
    spread_bp: number | null
    status: string | null
    threshold: SpreadThreshold | null
  }
  tracking_index: TrackingIndexBrief | null
  performance: Performance | null
  breakdown: BreakdownDim[]
  score_date: string
}

export interface SearchItem {
  type: 'index' | 'etf'
  code: string
  name: string
  sub: string
  score: number | null
  quadrant: string | null
  quadrant_color: string | null
}

export interface SearchResponse {
  q: string
  indexes: SearchItem[]
  etfs: SearchItem[]
}

export interface AboutResponse {
  system: string
  scoring_version: string
  api_version: string
  description: string
  formulas: string[]
  quadrants: { key: string; name: string; position: string; color?: string }[]
  grades: { min: number; label: string; color: string }[]
  confidence_legend: Record<string, { missing_max: number; label: string; mark: string }>
  data_update: {
    index_score_date: string | null
    etf_score_date: string | null
    last_run: {
      run_date: string | null
      status: string | null
      indexes_scored: number | null
      etfs_scored: number | null
      data_confidence: string | null
      message: string | null
    } | null
  }
  disclaimer: string
}
