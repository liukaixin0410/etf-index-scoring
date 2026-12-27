import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Alert, Col, Descriptions, Row, Spin, Table, Tag, Tooltip,
} from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { ArrowLeftOutlined, FileTextOutlined, InfoCircleOutlined } from '@ant-design/icons'
import { fetchIndexDetail } from '../api/client'
import type { IndexComponent, IndexDetail } from '../api/types'
import {
  fmtAnnualized, fmtPctile, fmtPrice, fmtScore, fmtCert, fmtPctChange,
  pctileColor, retColor,
} from '../utils/format'
import { ScoreGauge } from '../components/ScoreGauge'
import { BargainPanel } from '../components/BargainPanel'
import { ScoreBreakdownTable } from '../components/ScoreBreakdownTable'
import { KpiItem, KpiBlock, SoftTag } from '../components/Kpi'
import { PerformanceCard } from '../components/PerformanceCard'
import { YearlyRiskCard } from '../components/YearlyRiskCard'
import { PriceChart } from '../components/PriceChart'
import { EtfTable } from '../components/EtfTable'

export default function IndexDetailPage() {
  const { code } = useParams<{ code: string }>()
  const [data, setData] = useState<IndexDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!code) return
    setLoading(true)
    setError(null)
    fetchIndexDetail(code)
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
        <Alert type="error" showIcon message="未找到该指数评分" description={error ?? '未知错误'} style={{ borderRadius: 12 }} />
      </div>
    )
  }

  const d = data
  const s = d.score
  const m = d.methodology
  // 编制信息全空时不渲染卡片，避免顶部出现整排「—」
  const hasMethodology = !!(
    m && (m.methodology || m.index_full_name || m.publisher || m.base_date || m.base_point ||
      m.publish_date || m.rebalance_freq || m.cons_number != null)
  )
  const b = d.bargain
  const cert = s.certainty_factor ?? 0
  const dimScoreMap: Record<string, number | null> = {
    估值面: s.dims.valuation,
    技术面: s.dims.tech,
    资金面: s.dims.fund,
    宏观适配性: s.dims.macro,
  }
  const verticalFinal = s.vertical_score != null ? s.vertical_score * cert : null
  const horizontalFinal = s.horizontal_score != null ? s.horizontal_score * cert : null

  return (
    <div className="fade-in">
      <BackButton />

      {/* ===== 标题行 ===== */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: 24, fontWeight: 800 }}>{d.info.index_name}</h2>
            {s.grade_label && (
              <SoftTag color={s.grade_color} style={{ fontSize: 13 }}>
                {s.grade_label}
              </SoftTag>
            )}
            {d.health.penalty && <Tag color="error">健康度异常</Tag>}
          </div>
          <div style={{ color: '#64748b', fontSize: 13, marginTop: 6 }}>
            {d.info.market} · {d.info.index_type} · {d.info.asset_class} · 代码 {d.info.index_code} · 评分日 {d.score_date}
          </div>
        </div>
        {s.strategy_quadrant && (
          <SoftTag color={s.quadrant_color} style={{ fontSize: 13, padding: '2px 12px' }}>
            {s.strategy_quadrant}
          </SoftTag>
        )}
      </div>

      {/* ===== 近 20 年价格走势图（页面最上方第一张图） ===== */}
      {d.performance?.price_history && d.performance.price_history.length >= 2 && (
        <div className="card card-pad" style={{ marginBottom: 16 }}>
          <div className="section-title">
            近 20 年价格走势
            <span style={{ fontSize: 12, color: '#94a3b8', fontWeight: 400, marginLeft: 10 }}>
              {d.performance.price_history[0][0]} → {d.performance.price_history[d.performance.price_history.length - 1][0]}
              {' · '}指数日线收盘 · 悬停查看当日价格，滚轮/滑块可缩放
            </span>
          </div>
          <PriceChart data={d.performance.price_history} />
        </div>
      )}

      {/* ===== 指数编制方案（顶部展示） ===== */}
      {hasMethodology && (
        <div className="card card-pad" style={{ marginBottom: 16 }}>
          <div className="section-title">
            <FileTextOutlined /> 指数编制方案
            {m.methodology_url && (
              <a href={m.methodology_url} target="_blank" rel="noreferrer" style={{ fontSize: 13, fontWeight: 400, marginLeft: 10 }}>
                官方原文 ↗
              </a>
            )}
          </div>
          <Descriptions column={{ xs: 1, sm: 2, lg: 3 }} size="small" bordered items={[
            { key: 'full', label: '指数全称', children: m.index_full_name ?? '—', span: 2 },
            { key: 'pub', label: '发布机构', children: m.publisher ?? '—' },
            { key: 'base', label: '基日', children: m.base_date ?? '—' },
            { key: 'bp', label: '基点', children: m.base_point ?? '—' },
            { key: 'pd', label: '发布日期', children: m.publish_date ?? '—' },
            { key: 'rb', label: '调样频率', children: m.rebalance_freq ?? '—' },
            { key: 'cn', label: '成分数量', children: m.cons_number != null ? `${m.cons_number} 只` : '—' },
          ]} />
          {m.methodology && (
            <div style={{ marginTop: 12, fontSize: 13, color: '#334155', lineHeight: 1.9, background: '#f8fafc', borderRadius: 10, padding: '12px 14px', whiteSpace: 'pre-wrap' }}>
              {m.methodology}
            </div>
          )}
        </div>
      )}

      {/* ===== 核心指标总览条（一屏看全，无折叠） ===== */}
      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="section-title">核心指标总览</div>
        <Row gutter={[12, 12]} align="stretch">
          <Col xs={24} md={6}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%' }}>
              <ScoreGauge value={s.total_score} height={132} label="综合评分" />
              <div style={{ marginTop: 4, fontSize: 13, color: '#475569' }}>
                建议仓位 <b style={{ color: '#0f172a' }}>{s.position_advice ?? '—'}</b>
              </div>
            </div>
          </Col>

          <Col xs={24} md={6}>
            <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(2, minmax(0,1fr))', height: '100%' }}>
              <KpiItem label="确定性系数" value={fmtCert(s.certainty_factor)} sub="系数越低越保守" />
              <KpiItem label="横向竞争力" value={fmtScore(s.horizontal_score)} sub="同市场排名口径" />
              <KpiItem label="纵向自身分" value={fmtScore(s.vertical_score)} sub="四维度加权" />
              <KpiItem label="健康度" value={d.health.penalty ? '异常' : (d.health.status ?? '正常')} tone={d.health.penalty ? '#dc2626' : '#16a34a'} />
            </div>
          </Col>

          <Col xs={24} md={6}>
            <div className="kpi-block">
              <BargainPanel
                compact
                score={b.score}
                grade={b.grade}
                safety={b.safety}
                oversold={b.oversold}
                capital={b.capital}
              />
            </div>
          </Col>

          <Col xs={24} md={6}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, height: '100%' }}>
              <KpiBlock title="估值-动量提示">
                {s.dims.valuation != null && s.dims.tech != null ? (
                  <div style={{ fontSize: 12.5, color: '#334155', lineHeight: 1.6 }}>
                    <SoftTag
                      color={s.dims.valuation >= 60 && s.dims.tech <= 45 ? '#16a34a' : s.dims.valuation < 40 ? '#ca8a04' : '#6b7280'}
                      style={{ marginInlineEnd: 6 }}
                    >
                      {s.dims.valuation >= 60 && s.dims.tech <= 45 ? '低估区' : s.dims.valuation < 40 ? '偏贵区' : '中性区'}
                    </SoftTag>
                    {s.dims.valuation >= 60 && s.dims.tech <= 45
                      ? '估值处于低位、趋势尚未反转，适合分批左侧布局，等待趋势确认后加仓。'
                      : s.dims.valuation < 40
                        ? '估值偏高，安全边际不足，追高需谨慎，建议等待回落。'
                        : '估值与趋势均无极端信号，按既定仓位纪律执行即可。'}
                  </div>
                ) : <span style={{ color: '#94a3b8', fontSize: 12 }}>数据不足</span>}
              </KpiBlock>
              <KpiBlock title="全市场 / 同市场排名">
                <div style={{ fontSize: 15, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
                  {d.ranking.rank_all ?? '—'} <span style={{ fontSize: 12, color: '#94a3b8', fontWeight: 400 }}>/ {d.ranking.total_universe}</span>
                  <span style={{ margin: '0 8px', color: '#e2e8f0' }}>|</span>
                  {d.ranking.rank_market ?? '—'} <span style={{ fontSize: 12, color: '#94a3b8', fontWeight: 400 }}>/ {d.ranking.market_universe}</span>
                </div>
              </KpiBlock>
            </div>
          </Col>
        </Row>
        <div className="kpi-formula">
          纵向自身分（四维度加权）{fmtScore(s.vertical_score)} × 确定性 {fmtCert(s.certainty_factor)}
          {' '}= <b>{verticalFinal != null ? verticalFinal.toFixed(1) : '—'}</b>
          {'　｜　'}
          横向竞争力分（同市场排名）{fmtScore(s.horizontal_score)} × 确定性 {fmtCert(s.certainty_factor)}
          {' '}= <b>{horizontalFinal != null ? horizontalFinal.toFixed(1) : '—'}</b>
          {'　｜　'}综合分以两者结合的最终口径为准；确定性系数越低，评级与仓位上限越保守。
        </div>
      </div>

      {/* ===== 评分明细：一张平铺大表 ===== */}
      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="section-title">评分明细（原始值 → 单项分 → 权重 → 加权贡献，全部平铺）</div>
        <ScoreBreakdownTable breakdown={d.breakdown} dimScores={dimScoreMap} />
      </div>

      {/* ===== 权重股：全部平铺 + 近 1–20 年年化横向列 ===== */}
      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="section-title">
          前十大权重股（{d.components.length} 只）
          <Tooltip title="个股年化取自身复权日线：自 N 年前那一年 1 月首个交易日收盘算至最新交易日（含今年），按 N 年复利开方；成立晚于起点年时自实际首个交易日起算，不足年限显示 —；可点击表头排序，名称列冻结、横向滚动查看全部年限。">
            <InfoCircleOutlined style={{ color: '#94a3b8', fontSize: 13 }} />
          </Tooltip>
        </div>
        <Table<IndexComponent>
          size="small"
          rowKey="component_code"
          columns={componentCols}
          dataSource={d.components}
          pagination={false}
          scroll={{ x: 2210 }}
        />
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

      {/* ===== 关联 ETF ===== */}
      <div className="card card-pad">
        <div className="section-title">关联 ETF（{d.related_etfs.length} 只）</div>
        <EtfTable data={d.related_etfs} loading={false} />
      </div>
    </div>
  )
}

function BackButton() {
  return (
    <Link to="/" style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: '#0369a1', fontSize: 13, marginBottom: 12 }}>
      <ArrowLeftOutlined /> 返回指数排行榜
    </Link>
  )
}

const PctileTitle = ({ text, tip }: { text: string; tip: string }) => (
  <span>
    {text}
    <Tooltip title={tip}><InfoCircleOutlined style={{ marginLeft: 4, color: '#94a3b8', fontSize: 12 }} /></Tooltip>
  </span>
)

// 权重股年化列：从个股 performance 数组里按年限取值，不足显示 —
function annualReturnOf(r: IndexComponent, years: number): number | null {
  return r.performance?.find((h) => h.years === years)?.annual_return ?? null
}

const baseCols: ColumnsType<IndexComponent> = [
  { title: '#', dataIndex: 'rank_in_index', width: 48, align: 'center', fixed: 'left' },
  {
    title: '名称', dataIndex: 'component_name', width: 150, fixed: 'left',
    render: (v: string) => <span style={{ fontWeight: 600, color: '#0f172a' }}>{v}</span>,
  },
  { title: '权重%', dataIndex: 'weight', width: 72, align: 'center', sorter: (a, b) => (a.weight ?? 0) - (b.weight ?? 0), render: (v: number | null) => v == null ? '—' : v.toFixed(2) },
  {
    title: '今日涨跌', dataIndex: 'day_change', width: 80, align: 'center',
    sorter: (a, b) => (a.day_change ?? 0) - (b.day_change ?? 0),
    render: (v: number | null) => v == null
      ? <span style={{ color: '#cbd5e1' }}>—</span>
      : <span style={{ color: retColor(v), fontWeight: 600 }}>{fmtPctChange(v)}</span>,
  },
  { title: '最新价', dataIndex: 'price', width: 76, align: 'right', render: (v: number | null) => fmtPrice(v) },
  { title: <PctileTitle text="价格分位" tip="当前股价在近一年区间中的百分位：绿色=近一年低位（≤30%），红色=高位（≥70%）。悬停可看 PE/PB 估值分位。" />,
    dataIndex: 'price_pctile_1y', width: 100, align: 'center',
    sorter: (a, b) => (a.price_pctile_1y ?? 0) - (b.price_pctile_1y ?? 0),
    render: (v: number | null, r) => (v == null
      ? <span style={{ color: '#cbd5e1' }}>—</span>
      : <Tooltip title={`PE ${r.pe != null ? r.pe.toFixed(1) : '亏损/—'}｜PB ${r.pb != null ? r.pb.toFixed(2) : '—'}`}>
          <span style={{ color: pctileColor(v), fontWeight: 600 }}>{fmtPctile(v)}</span>
        </Tooltip>) },
  { title: 'PE', dataIndex: 'pe', width: 80, align: 'right', render: (v: number | null, r) => r.is_loss
    ? <Tooltip title="亏损企业，PE 无意义，请看 PB 分位"><Tag color="default" style={{ margin: 0 }}>亏损</Tag></Tooltip>
    : v == null ? <span style={{ color: '#cbd5e1' }}>—</span> : v.toFixed(1) },
  { title: <PctileTitle text="PE分位" tip="PE 在近一年的百分位；亏损企业不适用。" />,
    dataIndex: 'pe_pctile_1y', width: 84, align: 'center',
    sorter: (a, b) => (a.pe_pctile_1y ?? 0) - (b.pe_pctile_1y ?? 0),
    render: (v: number | null) => <span style={{ color: pctileColor(v), fontWeight: v == null ? 400 : 600 }}>{fmtPctile(v)}</span> },
  { title: 'PB', dataIndex: 'pb', width: 76, align: 'right', render: (v: number | null) => v == null ? '—' : v.toFixed(2) },
  { title: <PctileTitle text="PB分位" tip="当前市净率 PB 在近一年区间中的百分位：绿色=近一年低位（≤30%），红色=高位（≥70%）。周期股利润亏损、PE 失效时，PB 是更可靠的估值锚。" />,
    dataIndex: 'pb_pctile_1y', width: 84, align: 'center',
    sorter: (a, b) => (a.pb_pctile_1y ?? 0) - (b.pb_pctile_1y ?? 0),
    render: (v: number | null) => <span style={{ color: pctileColor(v), fontWeight: v == null ? 400 : 600 }}>{fmtPctile(v)}</span> },
]

// 近 1–20 年个股年化收益列组（全部直接可见，不再行内展开）
const annualizedGroup: ColumnsType<IndexComponent>[number] = {
  title: '个股年化收益（自身日线，近 1–20 年，含今年）',
  children: Array.from({ length: 20 }, (_, i) => i + 1).map((y) => ({
    title: `${y}年`,
    width: 90,
    align: 'center' as const,
    sorter: (a: IndexComponent, b: IndexComponent) =>
      (annualReturnOf(a, y) ?? -9999) - (annualReturnOf(b, y) ?? -9999),
    render: (_: unknown, r: IndexComponent) => {
      const v = annualReturnOf(r, y)
      return v == null
        ? <span style={{ color: '#cbd5e1' }}>—</span>
        : <span className="num-nowrap" style={{ color: retColor(v), fontWeight: 600 }}>{fmtAnnualized(v)}</span>
    },
  })),
}

const componentCols: ColumnsType<IndexComponent> = [...baseCols, annualizedGroup]
