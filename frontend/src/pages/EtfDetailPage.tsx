import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Alert, Col, Row, Spin, Tag, Tooltip } from 'antd'
import { ArrowLeftOutlined, InfoCircleOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import { fetchEtfDetail } from '../api/client'
import type { EtfDetail } from '../api/types'
import {
  fmtAnnualized, fmtPremiumPct, fmtScaleYi, fmtSpreadBp, fmtTurnover, fmtScore,
} from '../utils/format'
import { ScoreGauge } from '../components/ScoreGauge'
import { ScoreBreakdownTable } from '../components/ScoreBreakdownTable'
import { KpiItem, KpiBlock, SoftTag } from '../components/Kpi'
import { PerformanceCard } from '../components/PerformanceCard'
import { YearlyRiskCard } from '../components/YearlyRiskCard'

export default function EtfDetailPage() {
  const { code } = useParams<{ code: string }>()
  const [data, setData] = useState<EtfDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!code) return
    setLoading(true)
    setError(null)
    fetchEtfDetail(code)
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : '加载失败'))
      .finally(() => setLoading(false))
  }, [code])

  if (loading) {
    return <div style={{ textAlign: 'center', padding: 120 }}><Spin size="large" /></div>
  }
  if (error || !data) {
    return (
      <div>
        <BackButton />
        <Alert type="error" showIcon message="未找到该基金评分" description={error ?? '未知错误'} style={{ borderRadius: 12 }} />
      </div>
    )
  }

  const d = data
  const s = d.score
  const info = d.info
  const spread = d.spread
  const ti = d.tracking_index
  const th = spread.threshold
  const circuitBreaker = s.premium_status?.includes('熔断')
    || (s.premium_badge?.status === 'error')

  const spreadTone = spread.status === '正常' ? '#16a34a'
    : spread.status === '偏宽' ? '#ca8a04' : '#dc2626'

  // 近 1/5 年年化统一取历史回测口径：N 年前 1 月首个交易日 → 最新（含今年）
  const horizonAnnual = (n: number) =>
    d.performance?.horizons?.find((h) => h.years === n)?.annual_return ?? null
  const ret5y = horizonAnnual(5)
  const ret1y = horizonAnnual(1)
  const yearTip = (n: number) => (
    <Tooltip title={`近 ${n} 年：${n} 年前那一年 1 月首个交易日收盘 → 最新交易日（含今年），按 ${n} 年复利开方；近 1 年即今年首个交易日至今的涨跌。`}>
      <InfoCircleOutlined style={{ fontSize: 11, color: '#94a3b8', marginLeft: 3 }} />
    </Tooltip>
  )

  return (
    <div className="fade-in">
      <BackButton />

      {/* ===== 标题行 ===== */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: 24, fontWeight: 800 }}>{info.etf_name}</h2>
            {s.grade_label && (
              <SoftTag color={s.grade_color} style={{ fontSize: 13 }}>
                {s.grade_label}
              </SoftTag>
            )}
            {d.premium_badge && (
              <Tooltip title={d.premium_badge.text}>
                <Tag color={d.premium_badge.tone === 'success' ? 'success' : d.premium_badge.tone === 'warning' ? 'warning' : 'error'}>
                  {d.premium_badge.emoji} {d.premium_badge.text}
                </Tag>
              </Tooltip>
            )}
          </div>
          <div style={{ color: '#64748b', fontSize: 13, marginTop: 6 }}>
            {info.market} · {info.etf_type} · 代码 {info.etf_code}
            {info.list_date ? ` · 上市 ${info.list_date}` : ''}
            {' · 评分日 '}{d.score_date}
          </div>
        </div>
        {s.strategy_quadrant && (
          <SoftTag color={s.quadrant_color} style={{ fontSize: 13, padding: '2px 12px' }}>
            {s.strategy_quadrant}
          </SoftTag>
        )}
      </div>

      {circuitBreaker && (
        <Alert
          type="error"
          showIcon
          message="高溢价熔断：QDII 额度紧张导致场内价格显著高于净值，当前不建议买入，注意溢价回归风险。"
          style={{ borderRadius: 12, marginBottom: 16 }}
        />
      )}

      {/* ===== 核心指标总览条 ===== */}
      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="section-title">核心指标总览</div>
        <Row gutter={[12, 12]} align="stretch">
          <Col xs={24} md={6}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%' }}>
              <ScoreGauge value={s.etf_total_score} height={132} label="综合评分" />
              <div style={{ marginTop: 4, fontSize: 13, color: '#475569' }}>
                建议仓位 <b style={{ color: '#0f172a' }}>{s.position_advice ?? '—'}</b>
              </div>
            </div>
          </Col>

          <Col xs={24} md={10}>
            <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(4, minmax(0,1fr))', height: '100%' }}>
              <KpiItem label="基金质量分" value={fmtScore(s.fund_quality_score)} tone="#0369a1" />
              <KpiItem label={<>近5年年化{yearTip(5)}</>} value={fmtAnnualized(ret5y)} tone={ret5y != null && ret5y < 0 ? '#16a34a' : ret5y != null && ret5y > 0 ? '#dc2626' : undefined} />
              <KpiItem label="基金规模" value={fmtScaleYi(info.fund_scale)} sub="元" />
              <KpiItem label="折溢价率" value={fmtPremiumPct(s.premium_pct)} tone={s.premium_pct != null && s.premium_pct >= 2 ? '#dc2626' : undefined} />
              <KpiItem label="买卖价差" value={fmtSpreadBp(spread.spread_bp)} tone={spreadTone} sub={spread.status ?? undefined} />
              <KpiItem label="日均成交额" value={fmtTurnover(s.turnover)} sub="近 20 日" />
              <KpiItem label="管理费率" value={info.fee_rate != null ? `${info.fee_rate.toFixed(2)}%` : '—'} />
              <KpiItem label={<>近1年年化{yearTip(1)}</>} value={fmtAnnualized(ret1y)} tone={ret1y != null && ret1y < 0 ? '#16a34a' : ret1y != null && ret1y > 0 ? '#dc2626' : undefined} />
            </div>
          </Col>

          <Col xs={24} md={8}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, height: '100%' }}>
              {ti && (
                <KpiBlock title="跟踪指数（点击查看指数详情）">
                  <Link to={`/index/${ti.index_code}`} style={{ display: 'block' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                      <b style={{ fontSize: 14 }}>{ti.index_name}</b>
                      <span style={{ fontSize: 12, color: '#94a3b8' }}>{ti.index_code}</span>
                      {ti.strategy_quadrant && (
                        <SoftTag color={ti.quadrant_color} style={{ margin: 0 }}>{ti.strategy_quadrant}</SoftTag>
                      )}
                      <b style={{ fontSize: 16, color: ti.grade_color ?? '#0369a1', marginLeft: 'auto' }}>
                        {fmtScore(ti.total_score)}
                      </b>
                    </div>
                  </Link>
                </KpiBlock>
              )}
              <KpiBlock title="买卖价差流动性状态">
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
                  <b style={{ fontSize: 16, color: spreadTone }}>{spread.status ?? '—'}</b>
                  <span style={{ fontSize: 12, color: '#64748b' }}>{fmtSpreadBp(spread.spread_bp)}</span>
                </div>
                {th && (
                  <div style={{ fontSize: 11.5, color: '#94a3b8', marginTop: 4, lineHeight: 1.6 }}>
                    阈值：≤{th.limit_bp} BP 正常；每超 {th.step_bp} BP 扣 {th.deduct_points} 分
                    {th.note ? `；${th.note}` : ''}
                  </div>
                )}
              </KpiBlock>
            </div>
          </Col>
        </Row>
        <div className="kpi-formula">
          <SafetyCertificateOutlined style={{ color: '#0369a1' }} />
          {' '}综合评分 = 跟踪指数综合评分 × 确定性系数 + 基金自身质量（规模 / 流动性 / 折溢价 / 价差）调整；
          高溢价或宽价差会直接扣分，QDII 额度紧张导致的溢价熔断时不建议买入。
        </div>
      </div>

      {/* ===== 评分明细：一张平铺大表 ===== */}
      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="section-title">
          评分明细（原始值 → 单项分 → 权重 → 加权贡献，全部平铺）
          <Tooltip title="包含基金质量分（规模、成交额、价差、折溢价）与跟踪指数评分的全部计算链；缺失指标会明确标红，不按 0 分冒充。">
            <InfoCircleOutlined style={{ color: '#94a3b8', fontSize: 13 }} />
          </Tooltip>
        </div>
        <ScoreBreakdownTable breakdown={d.breakdown} />
      </div>

      {/* ===== 历史回测 + 逐年风险：宽屏并排 ===== */}
      <Row className="detail-duo" gutter={16}>
        <Col xs={24} xl={12}>
          <PerformanceCard data={d.performance} />
        </Col>
        <Col xs={24} xl={12}>
          <YearlyRiskCard data={d.performance} />
        </Col>
      </Row>
    </div>
  )
}

function BackButton() {
  return (
    <Link to="/" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: '#0369a1', fontSize: 13, marginBottom: 12 }}>
      <ArrowLeftOutlined /> 返回基金排行榜
    </Link>
  )
}
