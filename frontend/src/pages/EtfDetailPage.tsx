import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  Button, Card, Col, Row, Tag, Skeleton, Result, Progress, Statistic, Divider, Alert, Space,
} from 'antd'
import { ArrowLeftOutlined } from '@ant-design/icons'
import type { EtfDetail } from '../api/types'
import { fetchEtfDetail } from '../api/client'
import { ScoreGauge } from '../components/ScoreGauge'
import { BreakdownPanel } from '../components/BreakdownPanel'
import { PerformanceCard } from '../components/PerformanceCard'
import { YearlyRiskCard } from '../components/YearlyRiskCard'
import { QuadrantTag } from '../components/QuadrantTag'
import { scoreColor } from '../theme/tokens'
import { fmtScaleYi, fmtPremiumPct, fmtSpreadBp, fmtTurnover } from '../utils/format'

export default function EtfDetailPage() {
  const { code } = useParams<{ code: string }>()
  const navigate = useNavigate()
  const [d, setD] = useState<EtfDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  useEffect(() => {
    if (!code) return
    let alive = true
    setLoading(true); setError(false)
    fetchEtfDetail(code)
      .then((r) => { if (alive) setD(r) })
      .catch(() => { if (alive) setError(true) })
      .finally(() => { if (alive) setLoading(false) })
    window.scrollTo(0, 0)
    return () => { alive = false }
  }, [code])

  if (loading) return <Card><Skeleton active paragraph={{ rows: 10 }} /></Card>
  if (error || !d) return <Result status="404" title="未找到该基金评分" extra={<Button onClick={() => navigate('/')}>返回首页</Button>} />

  const s = d.score
  const qualityDim = d.breakdown.find((b) => b.dimension === '基金质量')
  const circuit = d.premium_badge.tone === 'error'

  return (
    <div className="fade-in">
      <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/')} style={{ marginBottom: 12, paddingLeft: 0 }}>
        返回排行榜
      </Button>

      <div style={{ marginBottom: 16 }}>
        <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          {d.info.etf_name}
          <Tag>{d.info.market}</Tag>
          {circuit && <Tag color="error">🚫 {d.premium_badge.text}</Tag>}
        </h2>
        <div style={{ color: '#94a3b8', fontSize: 12, marginTop: 4 }}>
          代码 {d.info.etf_code} · 类型 {d.info.etf_type || '—'} · 更新时间 {d.score_date}
        </div>
      </div>

      {circuit && (
        <Alert
          type="error" showIcon style={{ marginBottom: 16, borderRadius: 12 }}
          message={`${d.premium_badge.status}：ETF 综合分已强制压至 ≤20 分，策略锁定「双重回避」，建议仓位 0%`}
          description="QDII 高溢价熔断机制：溢价率 >5% 触发强制回避；>10% 标注极端溢价。"
        />
      )}

      <Row gutter={16}>
        <Col xs={24} md={9}>
          <Card className="card fade-in-d1" style={{ marginBottom: 16 }}>
            <div className="section-title">ETF 综合分</div>
            <ScoreGauge value={s.etf_total_score} label={s.grade_label || ''} height={160} />
            <div style={{ textAlign: 'center' }}>
              <QuadrantTag name={s.strategy_quadrant} color={s.quadrant_color} />
            </div>
            <Divider style={{ margin: '12px 0' }} />
            <Row gutter={8}>
              <Col span={12}><Statistic title="基金质量分" value={s.fund_quality_score ?? '—'} precision={1}
                valueStyle={{ color: scoreColor(s.fund_quality_score), fontSize: 22 }} /></Col>
              <Col span={12}><Statistic title="建议仓位" value={s.position_advice || '—'} valueStyle={{ fontSize: 15 }} /></Col>
            </Row>
          </Card>

          <Card className="card fade-in-d2" style={{ marginBottom: 16 }}>
            <div className="section-title">关键指标</div>
            <Row gutter={[8, 12]}>
              <Col span={12}><Statistic title="基金规模" value={fmtScaleYi(d.info.fund_scale)} valueStyle={{ fontSize: 16 }} /></Col>
              <Col span={12}><Statistic title="折溢价率" value={fmtPremiumPct(s.premium_pct)}
                valueStyle={{ fontSize: 16, color: s.premium_pct != null && Math.abs(s.premium_pct) > 5 ? '#ef4444' : undefined }} /></Col>
              <Col span={12}><Statistic title="买卖价差" value={fmtSpreadBp(s.spread_bp)}
                valueStyle={{ fontSize: 16, color: d.spread.status === '警告' ? '#fb923c' : undefined }} /></Col>
              <Col span={12}><Statistic title="日均成交额" value={fmtTurnover(s.turnover)} valueStyle={{ fontSize: 16 }} /></Col>
            </Row>
          </Card>

          <PerformanceCard data={d.performance} />
          <YearlyRiskCard data={d.performance} />
        </Col>

        <Col xs={24} md={15}>
          {/* 基金质量拆解 */}
          <Card className="card fade-in-d1" style={{ marginBottom: 16 }} title="基金质量拆解">
            {qualityDim ? (
              <Row gutter={[16, 10]}>
                {qualityDim.indicators.map((ind) => (
                  <Col xs={24} sm={12} key={ind.indicator}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, marginBottom: 2 }}>
                      <span style={{ color: ind.missing ? '#94a3b8' : '#334155' }}>
                        {ind.indicator}
                        {ind.missing && <Tag style={{ marginLeft: 6, fontSize: 10 }}>缺失</Tag>}
                      </span>
                      <b style={{ color: scoreColor(ind.sub_score) }}>
                        {ind.sub_score == null ? '—' : ind.sub_score.toFixed(0)}
                      </b>
                    </div>
                    <Progress percent={ind.sub_score ?? 0} showInfo={false} size="small"
                      strokeColor={scoreColor(ind.sub_score)} trailColor="#eef2f7" />
                    <div style={{ fontSize: 11, color: '#94a3b8', marginTop: -2 }}>{ind.raw_value || '—'}</div>
                  </Col>
                ))}
              </Row>
            ) : <div style={{ color: '#94a3b8' }}>暂无质量拆解</div>}
          </Card>

          {/* 买卖价差阈值 */}
          <Card className="card fade-in-d2" style={{ marginBottom: 16 }} title="买卖价差状态">
            {d.spread.threshold ? (
              <Space direction="vertical" style={{ width: '100%' }}>
                <div>
                  当前价差 <b style={{ fontSize: 16 }}>{fmtSpreadBp(d.spread.spread_bp)}</b>
                  <Tag color={d.spread.status === '警告' ? 'warning' : d.spread.status === '仅标注' ? 'default' : 'success'}
                       style={{ marginLeft: 8 }}>{d.spread.status}</Tag>
                </div>
                <div style={{ fontSize: 13, color: '#64748b' }}>
                  该类 ETF 警告阈值 <b>{d.spread.threshold.limit_bp} BP</b>
                  {d.spread.threshold.step_bp > 0 && d.spread.threshold.deduct_points > 0
                    ? `，每超 ${d.spread.threshold.step_bp} BP 扣 ${d.spread.threshold.deduct_points} 分`
                    : `（${d.spread.threshold.note || '仅标注，暂不扣分'}）`}
                </div>
              </Space>
            ) : <div style={{ color: '#94a3b8' }}>无价差阈值配置</div>}
          </Card>

          {/* 跟踪指数简版 */}
          {d.tracking_index && (
            <Card className="card fade-in-d3" title="跟踪指数"
              extra={<Button type="link" size="small" onClick={() => navigate(`/index/${d.tracking_index!.index_code}`)}>
                查看指数详情 →
              </Button>}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap' }}>
                <div>
                  <div style={{ fontWeight: 700, fontSize: 16 }}>{d.tracking_index.index_name}</div>
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>
                    {d.tracking_index.market} · {d.tracking_index.index_type}
                  </div>
                </div>
                <div style={{ textAlign: 'center' }}>
                  <div style={{ fontSize: 26, fontWeight: 800, color: scoreColor(d.tracking_index.total_score) }}>
                    {d.tracking_index.total_score?.toFixed(1) ?? '—'}
                  </div>
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>指数综合分</div>
                </div>
                <div>
                  <QuadrantTag name={d.tracking_index.strategy_quadrant} color={d.tracking_index.quadrant_color} />
                  <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 6 }}>
                    确定性 {d.tracking_index.certainty_factor?.toFixed(2) ?? '—'}
                  </div>
                </div>
              </div>
              <div style={{ marginTop: 10, fontSize: 12, color: '#64748b' }}>
                ETF 综合分 = 指数综合分 × 60% + 基金质量分 × 40%
              </div>
            </Card>
          )}
        </Col>
      </Row>

      <Card className="card fade-in-d3" style={{ marginTop: 16 }} title="完整计算链（基金质量）">
        <BreakdownPanel breakdown={d.breakdown} />
      </Card>
    </div>
  )
}
