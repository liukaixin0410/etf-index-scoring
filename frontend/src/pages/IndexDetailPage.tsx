import { useEffect, useState, type CSSProperties } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  Button, Card, Col, Row, Tag, Skeleton, Result, Table, Statistic, Divider, Space, Descriptions, Tooltip,
} from 'antd'
import { ArrowLeftOutlined } from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import type { IndexDetail, IndexComponent, EtfListItem, StockHorizon } from '../api/types'
import { fetchIndexDetail } from '../api/client'
import { ScoreGauge } from '../components/ScoreGauge'
import { BargainPanel } from '../components/BargainPanel'
import { DimBars } from '../components/DimBars'
import { BreakdownPanel } from '../components/BreakdownPanel'
import { PerformanceCard } from '../components/PerformanceCard'
import { YearlyRiskCard } from '../components/YearlyRiskCard'
import { QuadrantTag } from '../components/QuadrantTag'
import { ScoreText } from '../components/ScoreText'
import { SIGNAL_COLOR } from '../theme/tokens'
import { fmtWeight, fmtPctChange, fmtPrice, fmtPctile, pctileColor, fmtAnnualized, retColor } from '../utils/format'

export default function IndexDetailPage() {
  const { code } = useParams<{ code: string }>()
  const navigate = useNavigate()
  const [d, setD] = useState<IndexDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [showAll, setShowAll] = useState(false)

  useEffect(() => {
    if (!code) return
    let alive = true
    setLoading(true); setError(false); setShowAll(false)
    fetchIndexDetail(code)
      .then((r) => { if (alive) setD(r) })
      .catch(() => { if (alive) setError(true) })
      .finally(() => { if (alive) setLoading(false) })
    window.scrollTo(0, 0)
    return () => { alive = false }
  }, [code])

  if (loading) return <Card><Skeleton active paragraph={{ rows: 10 }} /></Card>
  if (error || !d) return <Result status="404" title="未找到该指数评分" extra={<Button onClick={() => navigate('/')}>返回首页</Button>} />

  const s = d.score
  const comps = showAll ? d.components : d.components.slice(0, 5)

  return (
    <div className="fade-in">
      <Button type="text" icon={<ArrowLeftOutlined />} onClick={() => navigate('/')} style={{ marginBottom: 12, paddingLeft: 0 }}>
        返回排行榜
      </Button>

      {/* 标题 */}
      <div style={{ marginBottom: 16 }}>
        <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          {d.info.index_name}
          <Tag>{d.info.market}</Tag>
          <Tag color="geekblue">{d.info.index_type}</Tag>
          {d.score.health_penalty && <Tag color="error">健康度异常</Tag>}
        </h2>
        <div style={{ color: '#94a3b8', fontSize: 12, marginTop: 4 }}>
          代码 {d.info.index_code} · 更新时间 {d.score_date}
        </div>
      </div>

      <Row gutter={16}>
        {/* 评分总览 */}
        <Col xs={24} md={9}>
          <Card className="card fade-in-d1" style={{ marginBottom: 16 }}>
            <div className="section-title">综合评分</div>
            <ScoreGauge value={s.total_score} label={s.grade_label || ''} height={170} />
            <div style={{ textAlign: 'center', marginTop: 4 }}>
              <QuadrantTag name={s.strategy_quadrant} color={s.quadrant_color} />
            </div>
            <Divider style={{ margin: '14px 0' }} />
            <Row gutter={8}>
              <Col span={12}><Statistic title="确定性系数" value={s.certainty_factor ?? '—'} precision={2} valueStyle={{ color: s.certainty_factor && s.certainty_factor >= 0.7 ? '#22c55e' : '#f59e0b', fontSize: 20 }} /></Col>
              <Col span={12}><Statistic title="建议仓位" value={s.position_advice || '—'} valueStyle={{ fontSize: 16 }} /></Col>
            </Row>
            <div style={{ marginTop: 12, fontSize: 12, color: '#64748b', lineHeight: 1.7 }}>
              纵向自身分 <b>{s.vertical_score?.toFixed(1) ?? '—'}</b> × 50% ＋
              横向竞争力 <b>{s.horizontal_score?.toFixed(1) ?? '—'}</b> × 50%
            </div>
          </Card>

          {/* 买入时机 */}
          <Card className="card fade-in-d2" style={{ marginBottom: 16 }} title="🎯 买入时机信号">
            <BargainPanel score={d.bargain.score} grade={d.bargain.grade}
              safety={d.bargain.safety} oversold={d.bargain.oversold} capital={d.bargain.capital} />
          </Card>
        </Col>

        <Col xs={24} md={15}>
          {/* 四维度 */}
          <Card className="card fade-in-d1" style={{ marginBottom: 16 }} title="四维度评分（点击展开子指标）">
            <DimBars dims={s.dims} breakdown={d.breakdown} />
          </Card>

          {/* 信号 + 健康度 + 横向排名 */}
          <Row gutter={16}>
            <Col xs={24} sm={8}>
              <Card className="card fade-in-d2" style={{ marginBottom: 16 }} size="small">
                <div style={{ fontSize: 12, color: '#94a3b8' }}>估值-动量提示</div>
                <Tag color={SIGNAL_COLOR[s.quadrant_signal || ''] || '#94a3b8'}
                     style={{ marginTop: 6, borderRadius: 999 }}>
                  {s.quadrant_signal || '均衡区'}
                </Tag>
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card className="card fade-in-d2" style={{ marginBottom: 16 }} size="small">
                <div style={{ fontSize: 12, color: '#94a3b8' }}>底层健康度</div>
                <div style={{ marginTop: 6, fontWeight: 700,
                  color: d.health.penalty ? '#ef4444' : d.health.status === '不适用' ? '#94a3b8' : '#22c55e' }}>
                  {d.health.status || '正常'}
                </div>
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card className="card fade-in-d3" style={{ marginBottom: 16 }} size="small">
                <div style={{ fontSize: 12, color: '#94a3b8' }}>横向竞争力排名</div>
                <div style={{ marginTop: 6 }}>
                  全市场 <b>#{d.ranking.rank_all}</b> / {d.ranking.total_universe}
                  <span style={{ marginLeft: 10 }}>同市场 <b>#{d.ranking.rank_market}</b> / {d.ranking.market_universe}</span>
                </div>
              </Card>
            </Col>
          </Row>

          {/* 编制方案 */}
          {d.methodology && (d.methodology.index_full_name || d.methodology.publisher || d.methodology.base_date
            || d.methodology.publish_date || d.methodology.rebalance_freq || d.methodology.cons_number != null
            || d.methodology.methodology) && (
            <Card className="card fade-in-d2" style={{ marginBottom: 16 }}
              title="编制方案"
              extra={d.methodology.methodology_url ? (
                <a href={d.methodology.methodology_url} target="_blank" rel="noreferrer">官方编制方案 ↗</a>
              ) : null}>
              <Descriptions size="small" column={{ xs: 1, sm: 2, md: 3 }} style={{ marginBottom: d.methodology.methodology ? 12 : 0 }}>
                {d.methodology.index_full_name && (
                  <Descriptions.Item label="指数全称" span={3}>{d.methodology.index_full_name}</Descriptions.Item>
                )}
                {d.methodology.publisher && (
                  <Descriptions.Item label="编制机构">{d.methodology.publisher}</Descriptions.Item>
                )}
                {d.methodology.base_date && (
                  <Descriptions.Item label="基日">{d.methodology.base_date}{d.methodology.base_point ? `（基点 ${d.methodology.base_point}）` : ''}</Descriptions.Item>
                )}
                {d.methodology.publish_date && (
                  <Descriptions.Item label="发布日期">{d.methodology.publish_date}</Descriptions.Item>
                )}
                {d.methodology.rebalance_freq && (
                  <Descriptions.Item label="调样频率">{d.methodology.rebalance_freq}</Descriptions.Item>
                )}
                {d.methodology.cons_number != null && (
                  <Descriptions.Item label="成分数量">{d.methodology.cons_number} 只</Descriptions.Item>
                )}
              </Descriptions>
              {d.methodology.methodology && (
                <div style={{ fontSize: 13, color: '#475569', lineHeight: 1.8, whiteSpace: 'pre-wrap' }}>
                  {d.methodology.methodology}
                </div>
              )}
            </Card>
          )}

          {/* 前十大权重股 */}
          <Card className="card fade-in-d2" style={{ marginBottom: 16 }}
            title={`前十大权重股（${d.components.length} 只）`}
            extra={<Space>
              <span style={{ fontSize: 12, color: '#94a3b8', fontWeight: 400 }}>点击行首箭头看近 1–20 年回测</span>
              {d.components.length > 5 && (
              <Button type="link" size="small" onClick={() => setShowAll(!showAll)}>
                {showAll ? '收起' : `展开全部 ${d.components.length} 只`}
              </Button>
              )}
            </Space>}>
            {d.components.length === 0 ? (
              <div style={{ color: '#94a3b8', fontSize: 13 }}>该市场成分股权重数据暂不可用</div>
            ) : (
              <Table<IndexComponent>
                rowKey="component_code"
                size="small"
                pagination={false}
                dataSource={comps}
                columns={componentCols}
                scroll={{ x: 905 }}
                expandable={{
                  expandedRowRender: (r) => <StockPerfTable horizons={r.performance ?? []} />,
                  rowExpandable: (r) => !!r.performance && r.performance.length > 0,
                }}
              />
            )}
          </Card>
        </Col>
      </Row>

      {/* 历史回测 */}
      <PerformanceCard data={d.performance} />
      <YearlyRiskCard data={d.performance} />

      {/* 关联 ETF */}
      <Card className="card fade-in-d2" style={{ marginBottom: 16 }} title={`关联 ETF（${d.related_etfs.length} 只，按基金质量分排序）`}>
        <Table<EtfListItem>
          rowKey="etf_code"
          size="small"
          dataSource={d.related_etfs}
          pagination={{ pageSize: 8, showSizeChanger: false }}
          onRow={(r) => ({ onClick: () => navigate(`/etf/${r.etf_code}`), style: { cursor: 'pointer' } })}
          columns={[
            { title: 'ETF', dataIndex: 'etf_name', render: (v, r) => (
              <Space>
                <span style={{ fontWeight: 600 }}>{v}</span>
                <span style={{ color: '#94a3b8', fontSize: 12 }}>{r.etf_code}</span>
              </Space>
            ) },
            { title: 'ETF综合分', dataIndex: 'etf_total_score', align: 'center', sorter: (a, b) => (a.etf_total_score ?? -1) - (b.etf_total_score ?? -1),
              render: (v: number) => <ScoreText value={v} size={15} /> },
            { title: '基金质量分', dataIndex: 'fund_quality_score', align: 'center', sorter: (a, b) => (a.fund_quality_score ?? -1) - (b.fund_quality_score ?? -1),
              render: (v: number) => <ScoreText value={v} size={14} /> },
            { title: '溢价率', dataIndex: 'premium_pct', align: 'center',
              render: (v: number) => <span style={{ color: v != null && Math.abs(v) > 5 ? '#ef4444' : '#475569' }}>{v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`}</span> },
            { title: '状态', dataIndex: 'premium_status', render: (_v, r) => <span>{r.premium_badge.emoji} {r.premium_badge.text}</span> },
            { title: '策略', dataIndex: 'strategy_quadrant', render: (v: string, r) => <QuadrantTag name={v} color={r.quadrant_color} size="small" /> },
          ]}
        />
      </Card>

      {/* 完整计算链 */}
      <Card className="card fade-in-d3" title="完整计算链（原始值 → 单项分 → 加权贡献）">
        <BreakdownPanel breakdown={d.breakdown} />
      </Card>
    </div>
  )
}

const PctileTitle = ({ text, tip }: { text: string; tip: string }) => (
  <Tooltip title={tip}>
    <span style={{ cursor: 'help', borderBottom: '1px dashed #cbd5e1' }}>{text}</span>
  </Tooltip>
)

const perfCellStyle: CSSProperties = {
  border: '1px solid #e2e8f0', padding: '4px 10px', textAlign: 'center', whiteSpace: 'nowrap',
}

function StockPerfTable({ horizons }: { horizons: StockHorizon[] }) {
  const hasValue = horizons.some((h) => h.annual_return != null || h.price_pctile != null)
  if (!hasValue) return <span style={{ color: '#94a3b8', fontSize: 13 }}>暂无足够历史行情</span>
  return (
    <div>
      <div style={{ fontSize: 12, color: '#64748b', marginBottom: 6 }}>
        近 1–20 年逐年回测（复权收盘价，分红再投资口径，与指数/ETF 详情一致）
        <Tooltip title="年化收益率＝(当前收盘/n 年前交易日收盘)^(1/n)-1，起点缺口超 45 个自然日的年限置空；价格分位＝当前收盘在该持有期全部交易日收盘价中的百分位（绿≤30% 低位、红≥70% 高位）。成立不足年限显示—。">
          <span style={{ cursor: 'help', marginLeft: 6, borderBottom: '1px dashed #cbd5e1' }}>口径说明</span>
        </Tooltip>
      </div>
      <table style={{ borderCollapse: 'collapse', fontSize: 12, background: '#f8fafc' }}>
        <thead>
          <tr>
            <th style={{ ...perfCellStyle, background: '#f1f5f9', color: '#475569', fontWeight: 600 }}>持有期</th>
            {horizons.map((h) => (
              <th key={h.years} style={{ ...perfCellStyle, background: '#f1f5f9', color: '#475569', fontWeight: 600 }}>近{h.years}年</th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <td style={{ ...perfCellStyle, color: '#475569' }}>年化收益率</td>
            {horizons.map((h) => (
              <td key={h.years} style={{ ...perfCellStyle, color: retColor(h.annual_return), fontWeight: 600 }}>
                {fmtAnnualized(h.annual_return)}
              </td>
            ))}
          </tr>
          <tr>
            <td style={{ ...perfCellStyle, color: '#475569' }}>价格分位</td>
            {horizons.map((h) => (
              <td key={h.years} style={{ ...perfCellStyle, color: pctileColor(h.price_pctile), fontWeight: 600 }}>
                {h.price_pctile == null ? '—' : fmtPctile(h.price_pctile)}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  )
}

const componentCols: ColumnsType<IndexComponent> = [
  { title: '#', dataIndex: 'rank_in_index', width: 44, align: 'center', render: (v: number) => v ?? '—' },
  { title: '名称', dataIndex: 'component_name', width: 170,
    render: (v: string, r) => (
    <Space>
      <span style={{ fontWeight: 600 }}>{v}</span>
      <span style={{ color: '#94a3b8', fontSize: 12 }}>{r.component_code}</span>
    </Space>
  ) },
  { title: '权重', dataIndex: 'weight', width: 80, align: 'center', sorter: (a, b) => (a.weight ?? 0) - (b.weight ?? 0),
    render: (v: number) => <b style={{ color: '#0ea5e9' }}>{fmtWeight(v)}</b> },
  { title: '今日涨跌', dataIndex: 'day_change', width: 90, align: 'center', sorter: (a, b) => (a.day_change ?? 0) - (b.day_change ?? 0),
    render: (v: number) => <span style={{ color: v != null ? (v >= 0 ? '#ef4444' : '#22c55e') : '#cbd5e1', fontWeight: 600 }}>{fmtPctChange(v)}</span> },
  { title: '最新价', dataIndex: 'price', width: 90, align: 'center', sorter: (a, b) => (a.price ?? 0) - (b.price ?? 0),
    render: (v: number) => <span style={{ color: '#334155' }}>{fmtPrice(v)}</span> },
  { title: <PctileTitle text="价格分位" tip="当前价格在近一年收盘价区间中的百分位：绿色=价格处于近一年低位（≤30%），红色=高位（≥70%）" />,
    dataIndex: 'price_pctile_1y', width: 90, align: 'center',
    sorter: (a, b) => (a.price_pctile_1y ?? 0) - (b.price_pctile_1y ?? 0),
    render: (v: number) => <span style={{ color: pctileColor(v), fontWeight: 600 }}>{fmtPctile(v, 2)}</span> },
  { title: <PctileTitle text="PE(TTM)" tip="滚动 12 个月市盈率（百度股市通 TTM 口径；美股取行情源动态值）。负值=TTM 亏损，显示「亏损」；周期股亏损期 PE 不具参考意义，请改看 PB 分位。" />,
    dataIndex: 'pe', width: 84, align: 'center', sorter: (a, b) => (a.pe ?? 0) - (b.pe ?? 0),
    render: (v: number, r) => (v == null
      ? <span style={{ color: '#cbd5e1' }}>—</span>
      : (r.is_loss || v < 0)
        ? <Tag style={{ color: '#b45309', background: '#fef3c7', borderColor: '#fde68a', margin: 0 }}>亏损</Tag>
        : <span style={{ color: '#475569' }}>{v.toFixed(1)}</span>) },
  { title: <PctileTitle text="PE分位" tip="当前 PE(TTM) 在近一年 PE 区间中的百分位：绿色=低位（≤30%），红色=高位（≥70%）。当前 TTM 亏损或近一年发生过盈亏翻转时不适用（显示—，PE 跨正负不可比）；美股盈利时按近一年价格波动近似。" />,
    dataIndex: 'pe_pctile_1y', width: 90, align: 'center',
    sorter: (a, b) => (a.pe_pctile_1y ?? 0) - (b.pe_pctile_1y ?? 0),
    render: (v: number) => <span style={{ color: pctileColor(v), fontWeight: v == null ? 400 : 600 }}>{fmtPctile(v)}</span> },
  { title: <PctileTitle text="PB分位" tip="当前市净率 PB 在近一年区间中的百分位：绿色=近一年低位（≤30%），红色=高位（≥70%）。周期股利润亏损、PE 失效时，PB 是更可靠的估值锚。悬停看 PB 绝对值。" />,
    dataIndex: 'pb_pctile_1y', width: 84, align: 'center',
    sorter: (a, b) => (a.pb_pctile_1y ?? 0) - (b.pb_pctile_1y ?? 0),
    render: (v: number, r) => (v == null
      ? <span style={{ color: '#cbd5e1' }}>—</span>
      : <Tooltip title={`PB ${r.pb != null ? r.pb.toFixed(2) : '—'}`}>
          <span style={{ color: pctileColor(v), fontWeight: 600 }}>{fmtPctile(v)}</span>
        </Tooltip>) },
]
